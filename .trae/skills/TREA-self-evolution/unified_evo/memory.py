# -*- coding: utf-8 -*-
"""分层记忆：冻结提示 / 会话热记忆 / SQLite-FTS5 温记忆 / 技能冷记忆。

融合 Hermes 的“冻结快照 + 容量上限”、xiaoxue 的七层映射、
MIRAGE 的记忆衰减与 Mem0 式矛盾去重。全部使用标准库。
"""
from __future__ import annotations

import sqlite3
import threading
import time
import uuid
from collections import OrderedDict
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Tuple

from .config import Config
from .types import MemoryLevel, StoreError
from .utils import atomic_write, jaccard, now_iso, parse_iso, sha_text, tokenize, truncate


@dataclass
class MemoryHit:
    uid: str
    text: str
    level: MemoryLevel
    score: float
    category: str = "experience"
    importance: float = 0.5
    updated: str = ""

    def to_dict(self) -> Dict[str, Any]:
        return {
            "uid": self.uid, "text": self.text, "level": self.level.value,
            "score": round(self.score, 4), "category": self.category,
            "importance": self.importance, "updated": self.updated,
        }


def _trim_with_header(text: str, limit: int) -> str:
    if len(text) <= limit:
        return text
    marker = "\n...[已裁剪较早内容]...\n"
    head = ""
    first_line = text.splitlines()[0] if text.splitlines() else ""
    if first_line.startswith("#"):
        head = first_line + "\n"
    budget = limit - len(head) - len(marker)
    if budget <= 0:
        # 标题本身已占满容量：只保留标题，保证不突破上限
        return head[:limit]
    return head + marker + text[-budget:]


class FrozenMemory:
    """L0：常驻提示记忆，固定容量，原子写入。

    分词缓存：recall 跨层遍历时对 MEMORY/USER 反复 jaccard 扫描是
    可避免的 CPU 热点——首次 tokenize 后缓存 (text_hash → tokens)，
    write/append 时自动失效。
    """

    def __init__(self, path: Path, limit: int):
        self.path = path
        self.limit = max(200, int(limit))
        self._lock = threading.RLock()
        self._cache: Optional[List[Tuple[str, List[str]]]] = None  # [(text, tokens), ...]
        self.path.parent.mkdir(parents=True, exist_ok=True)
        if not self.path.exists():
            atomic_write(self.path, "# MEMORY\n")

    def read(self) -> str:
        try:
            return self.path.read_text(encoding="utf-8")
        except OSError as exc:
            raise StoreError(f"读取冻结记忆失败 {self.path}: {exc}") from exc

    def write(self, text: str) -> None:
        with self._lock:
            atomic_write(self.path, _trim_with_header(text, self.limit))
            self._cache = None  # 写后失效缓存

    def append(self, line: str) -> None:
        line = (line or "").strip()
        if not line:
            return
        with self._lock:
            current = self.read().rstrip("\n")
            self.write(f"{current}\n- {line}\n")

    def lines(self) -> List[str]:
        return [ln.strip("- ").strip() for ln in self.read().splitlines()
                if ln.strip() and not ln.strip().startswith("#")]

    def lines_with_tokens(self) -> List[Tuple[str, List[str]]]:
        """返回 [(text, tokens)]，带一次性分词缓存。"""
        with self._lock:
            if self._cache is None:
                self._cache = [(line, tokenize(line)) for line in self.lines()]
            return list(self._cache)

    def stats(self) -> Dict[str, Any]:
        text = self.read()
        return {"path": str(self.path), "chars": len(text), "limit": self.limit,
                "usage": round(len(text) / self.limit, 3) if self.limit else 0.0}


class HotMemory:
    """L1：会话内热记忆，LRU 淘汰。

    预存 tokens：recall 跨层遍历时 HOT 被反复 tokenize——
    add() 时把 tokens 存入 item["_tokens"]，recall 直接引用，
    避免对同一段 text 反复分词。
    """

    def __init__(self, max_items: int = 200):
        self.max_items = max(1, int(max_items))
        self._items: "OrderedDict[str, Dict[str, Any]]" = OrderedDict()
        self._lock = threading.RLock()

    def add(self, text: str, category: str = "experience", importance: float = 0.5) -> str:
        uid = sha_text(f"{category}:{text}")[:16]
        with self._lock:
            self._items[uid] = {
                "uid": uid, "text": text, "category": category,
                "importance": importance, "updated": now_iso(),
                "_tokens": tokenize(text),  # 预存，recall 直接用
            }
            self._items.move_to_end(uid)
            while len(self._items) > self.max_items:
                self._items.popitem(last=False)
        return uid

    def items(self) -> List[Dict[str, Any]]:
        with self._lock:
            return list(self._items.values())

    def items_with_tokens(self) -> List[Dict[str, Any]]:
        """与 items() 相同，但保证 _tokens 字段存在（add 时已预存）。"""
        return self.items()

    def clear(self) -> int:
        with self._lock:
            count = len(self._items)
            self._items.clear()
            return count

    def __len__(self) -> int:
        return len(self._items)


class WarmStore:
    """L2：SQLite 持久记忆 + FTS5 全文检索（不可用时降级为 LIKE）。

    并发模型：每个线程持有独立连接（thread-local），事务互不干扰；
    跨线程写由 SQLite 自身的写锁串行化，WAL + busy_timeout 避免
    “database is locked”。连接集合由 close() 统一回收。
    """

    def __init__(self, db_path: Path):
        self.db_path = db_path
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.RLock()
        self._local = threading.local()
        self._conns: List[sqlite3.Connection] = []
        self.fts_enabled = False
        self._init_schema()

    @property
    def _conn(self) -> sqlite3.Connection:
        """返回当前线程的连接；线程私有，避免共享事务/游标互相污染。"""
        conn = getattr(self._local, "conn", None)
        if conn is None:
            try:
                conn = sqlite3.connect(str(self.db_path), check_same_thread=False, timeout=30)
            except sqlite3.Error as exc:
                raise StoreError(f"打开记忆库失败 {self.db_path}: {exc}") from exc
            conn.row_factory = sqlite3.Row
            try:
                conn.execute("PRAGMA busy_timeout=30000")
                conn.execute("PRAGMA journal_mode=WAL")
                conn.execute("PRAGMA synchronous=NORMAL")
                # 关闭 SQLite 默认自动 checkpoint（4000 pages ≈ 16MB），改由我们显式控制
                conn.execute("PRAGMA wal_autocheckpoint=4000")
                # 额外性能：20MB page cache + 大页 mmap
                conn.execute("PRAGMA cache_size=-20000")
                try:
                    conn.execute("PRAGMA mmap_size=268435456")  # 256MB
                except sqlite3.Error:
                    pass  # 旧版 SQLite 不支持
            except sqlite3.Error:
                pass
            self._local.conn = conn
            with self._lock:
                self._conns.append(conn)
        return conn

    def _checkpoint(self, mode: str = "TRUNCATE") -> None:
        """用独立短连接做 WAL checkpoint，避免被连接池的长读者阻塞。

        经验：checkpoint 若复用持有读标记的连接池连接，会被 pin 住 WAL，
        导致 TRUNCATE 长期 busy 自锁。独立短连接 + 立即 close 是安全做法。
        """
        try:
            c = sqlite3.connect(str(self.db_path), timeout=30)
            c.execute("PRAGMA wal_checkpoint(" + mode + ")")
            c.close()
        except sqlite3.Error:
            pass

    def _init_schema(self) -> None:
        with self._lock:
            try:
                self._conn.executescript(
                    """
                    CREATE TABLE IF NOT EXISTS memories (
                        id INTEGER PRIMARY KEY AUTOINCREMENT,
                        uid TEXT UNIQUE NOT NULL,
                        text TEXT NOT NULL,
                        tok TEXT NOT NULL,
                        category TEXT NOT NULL DEFAULT 'experience',
                        tags TEXT NOT NULL DEFAULT '',
                        importance REAL NOT NULL DEFAULT 0.5,
                        quality REAL NOT NULL DEFAULT 0.0,
                        created TEXT NOT NULL,
                        updated TEXT NOT NULL,
                        accessed INTEGER NOT NULL DEFAULT 0,
                        hash TEXT NOT NULL
                    );
                    CREATE INDEX IF NOT EXISTS idx_memories_category ON memories(category);
                    CREATE INDEX IF NOT EXISTS idx_memories_hash ON memories(hash);
                    CREATE INDEX IF NOT EXISTS idx_memories_updated ON memories(updated);
                    """
                )
                self._conn.commit()
            except sqlite3.Error as exc:
                raise StoreError(f"初始化记忆库失败: {exc}") from exc
            try:
                # hash 唯一约束让“并发写入同一条记忆”收敛为一条，
                # 旧库若已存在重复 hash 则降级为普通索引。
                self._conn.execute("CREATE UNIQUE INDEX IF NOT EXISTS ux_memories_hash ON memories(hash)")
                self._conn.commit()
            except sqlite3.Error:
                self._conn.rollback()  # 旧库存在重复 hash，退化为普通索引
            try:
                self._conn.execute("CREATE VIRTUAL TABLE IF NOT EXISTS mem_fts USING fts5(tok, uid UNINDEXED)")
                self._conn.commit()
                self.fts_enabled = True
            except sqlite3.Error:
                self.fts_enabled = False

    # -- 写入 ----------------------------------------------------------
    def find_by_hash(self, hash_value: str) -> Optional[sqlite3.Row]:
        return self._conn.execute("SELECT * FROM memories WHERE hash=? LIMIT 1", (hash_value,)).fetchone()

    def recent(self, category: Optional[str], limit: int = 200) -> List[sqlite3.Row]:
        if category:
            sql = "SELECT * FROM memories WHERE category=? ORDER BY updated DESC, id DESC LIMIT ?"
            args: Tuple[Any, ...] = (category, limit)
        else:
            sql = "SELECT * FROM memories ORDER BY updated DESC, id DESC LIMIT ?"
            args = (limit,)
        return self._conn.execute(sql, args).fetchall()

    def insert(self, uid: str, text: str, tok: str, category: str, tags: str,
               importance: float, quality: float, hash_value: str) -> Tuple[str, bool]:
        """写入一条温记忆（原子 INSERT 或 ON CONFLICT(hash) TOUCH）。

        单条 SQL 完成：
        - 新 hash → INSERT RETURNING (uid, created=True)
        - hash 冲突 → DO UPDATE SET accessed=accessed+1, updated=excluded.updated
          RETURNING (uid, created=False)——无 rollback、无双查、FTS 无需更新
        """
        ts = now_iso()
        _SQL = (
            "INSERT INTO memories(uid,text,tok,category,tags,importance,quality,"
            "created,updated,accessed,hash) VALUES(?,?,?,?,?,?,?,?,?,0,?) "
            "ON CONFLICT(hash) DO UPDATE SET accessed=accessed+1, updated=excluded.updated "
            "RETURNING uid, (uid=excluded.uid) AS created"
        )
        try:
            row = self._conn.execute(_SQL, (uid, text, tok, category, tags,
                                            importance, quality, ts, ts, hash_value)).fetchone()
            created = bool(row["created"])
            if self.fts_enabled and created:
                self._conn.execute("INSERT INTO mem_fts(tok, uid) VALUES(?,?)", (tok, row["uid"]))
            # hash 冲突：行已存在，hash 相同 → tok 相同，FTS 无需更新
            self._conn.commit()
            return row["uid"], created
        except sqlite3.OperationalError:
            # 极旧 SQLite 不支持 ON CONFLICT ... RETURNING，降级到经典路径
            self._conn.rollback()
        except sqlite3.Error as exc:
            self._conn.rollback()
            raise StoreError(f"写入记忆失败: {exc}") from exc

        try:
            self._conn.execute(
                "INSERT INTO memories(uid,text,tok,category,tags,importance,quality,"
                "created,updated,accessed,hash) VALUES(?,?,?,?,?,?,?,?,?,0,?)",
                (uid, text, tok, category, tags, importance, quality, ts, ts, hash_value),
            )
            if self.fts_enabled:
                self._conn.execute("INSERT INTO mem_fts(tok, uid) VALUES(?,?)", (tok, uid))
            self._conn.commit()
            return uid, True
        except sqlite3.IntegrityError:
            self._conn.rollback()
            existing = self.find_by_hash(hash_value) or self.find_by_uid(uid)
            if existing is not None:
                self.touch(existing["uid"])
                return existing["uid"], False
            raise StoreError("写入记忆失败：唯一约束冲突且无法定位既有记录")
        except sqlite3.Error as exc:
            self._conn.rollback()
            raise StoreError(f"写入记忆失败: {exc}") from exc

    def insert_many(self, rows: List[Tuple]) -> Tuple[int, int]:
        """批量写入多条温记忆，**单事务包裹**，把 N 次磁盘刷盘降到 1 次。

        参数 rows 每条格式与 insert() 参数一致：
        (uid, text, tok, category, tags, importance, quality, hash_value)

        返回 (created, updated)。ON CONFLICT(hash) DO UPDATE 自动区分新建/更新，
        不再需要先 SELECT 再 INSERT 再 ROLLBACK。
        """
        if not rows:
            return 0, 0

        hashes_in_batch = {r[7] for r in rows}
        # 先查库里已有的 hash——用于精确统计 created/updated
        cur = self._conn.execute(
            "SELECT hash FROM memories WHERE hash IN ({seq})".format(
                seq=",".join("?" * len(hashes_in_batch))
            ), list(hashes_in_batch))
        hashes_in_db = {row[0] for row in cur.fetchall()}

        now = now_iso()
        sql = (
            "INSERT INTO memories(uid,text,tok,category,tags,importance,quality,"
            "created,updated,accessed,hash) VALUES(?,?,?,?,?,?,?,?,?,0,?) "
            "ON CONFLICT(hash) DO UPDATE SET accessed=accessed+1, updated=excluded.updated"
        )
        params = [(uid, text, tok, category, tags, imp, qual, now, now, h)
                  for (uid, text, tok, category, tags, imp, qual, h) in rows]

        created = 0
        try:
            with self._conn:  # 上下文管理器 = 单事务，成功自动 commit
                self._conn.executemany(sql, params)
                # 精确统计：库里本来没有的 hash → 新建；本来有的 → updated
                new_hashes = hashes_in_batch - hashes_in_db
                created = sum(1 for r in rows if r[7] in new_hashes)
                # 同批内重复 hash：后几条也会 ON CONFLICT DO UPDATE → updated
                seen = set()
                for r in rows:
                    if r[7] in seen and r[7] in new_hashes:
                        created -= 1  # 同批内重复"新 hash"：第一条算 created，后续 updated
                    seen.add(r[7])
                # 批量同步 FTS（事务内一并完成）
                if self.fts_enabled and created > 0:
                    # 找真正新落库的行（accessed=1 表示首次写入）
                    new_rows = self._conn.execute(
                        "SELECT uid, tok FROM memories WHERE hash IN ({seq})"
                        .format(seq=",".join("?" * len(new_hashes))),
                        list(new_hashes)).fetchall()
                    for row in new_rows:
                        self._conn.execute(
                            "INSERT INTO mem_fts(tok, uid) VALUES(?,?)",
                            (row["tok"], row["uid"]))
        except sqlite3.OperationalError:
            created = updated_count = 0
            for uid, text, tok, category, tags, imp, qual, h in rows:
                _, was_created = self.insert(uid, text, tok, category, tags, imp, qual, h)
                if was_created:
                    created += 1
                else:
                    updated_count += 1
            return created, updated_count
        except sqlite3.Error as exc:
            self._conn.rollback()
            raise StoreError(f"批量写入记忆失败: {exc}") from exc

        updated_count = len(rows) - created
        return created, updated_count

    def find_by_uid(self, uid: str) -> Optional[sqlite3.Row]:
        return self._conn.execute("SELECT * FROM memories WHERE uid=? LIMIT 1", (uid,)).fetchone()

    def dedup_candidates(self, tokens: List[str], category: Optional[str],
                         limit: int = 50, fallback_limit: int = 200,
                         min_overlap: int = 2) -> List[sqlite3.Row]:
        """FTS BM25 召回 + SQL INSTR overlap 预过滤（Python 侧再 jaccard 精排）。

        注意：prefer_find_best_duplicate() 更高效——它把 jaccard 也下推到 SQL，
        Python 侧零 CPU 循环。本方法保留供 recall 等需要原始候选的场景使用。
        """
        if self.fts_enabled and tokens:
            fts_tokens = tokens[:16]
            expr = " OR ".join(f'"{t}"' for t in fts_tokens)
            limit_val = max(limit * 3, limit)
            sql = ("SELECT m.* FROM mem_fts JOIN memories m ON m.uid=mem_fts.uid "
                   "WHERE mem_fts MATCH ? ")
            args: List[Any] = [expr]
            if category:
                sql += "AND m.category=? "
                args.append(category)
            sql += f"ORDER BY bm25(mem_fts) LIMIT {limit_val}"
            try:
                rows = self._conn.execute(sql, args).fetchall()
            except sqlite3.Error:
                rows = None

            if rows:
                if min_overlap > 0 and len(fts_tokens) >= min_overlap:
                    instr_expr = " + ".join(
                        [f"(INSTR(m.tok, ?) > 0)"] * len(fts_tokens))
                    uids = [r["uid"] for r in rows]
                    placeholders = ",".join("?" * len(uids))
                    instr_args = fts_tokens + uids
                    filter_sql = (
                        f"SELECT * FROM memories WHERE uid IN ({placeholders}) "
                        f"AND ({instr_expr}) >= ?"
                    )
                    filter_args = instr_args + [min_overlap]
                    try:
                        filtered = self._conn.execute(filter_sql, filter_args).fetchall()
                        if filtered:
                            uid_pos = {uid: i for i, uid in enumerate(uids)}
                            filtered.sort(key=lambda r: uid_pos.get(r["uid"], 9999))
                            return filtered[:limit]
                    except sqlite3.Error:
                        pass
                return rows[:limit]

        return self.recent(category, fallback_limit)

    def find_best_duplicate(self, tokens: List[str], category: Optional[str],
                            threshold: float = 0.92,
                            hash_value: Optional[str] = None) -> Optional[Tuple[sqlite3.Row, float]]:
        """精确 hash 命中 + jaccard 语义命中，**单 SQL 查询返回 (row, sim)**。

        合并前 add() 上的两次 round-trip（find_by_hash → find_best_duplicate）为一次，
        sim 列由 SQL 直接内联，Python 侧不再重算 jaccard。

        返回:
          (row, 1.0)       —— hash 精确命中
          (row, sim<1.0)   —— jaccard 语义命中，sim ≥ threshold
          None             —— 库内无候选

        关键：SQL 文本从左到右 `?` 占位符顺序决定 args 拼接顺序，
        SELECT 子句里的 sim_expr 总是在 WHERE 之前，args 必须随之对齐。
        """
        if not tokens and not hash_value:
            return None

        q_count = len(tokens)
        thr_10k = int(round(threshold * 10000))

        # —— 按列前缀构建 SQL 表达式 ——
        def _build_sql_exprs(tok_col: str, hash_col: str) -> Dict[str, str]:
            ov = " + ".join([f"(INSTR({tok_col}, ?) > 0)"] * q_count)
            dc = (f"CASE WHEN {tok_col}='' THEN 0 "
                  f"ELSE length({tok_col})-length(replace({tok_col},' ',''))+1 END")
            jaccard_where = (
                f"({ov}) * (10000 + {thr_10k}) >= {thr_10k} * ((?) + ({dc}))"
            )
            jaccard_sim = (
                f"CASE WHEN ((?) + ({dc}) - ({ov})) = 0 THEN 0.0 "
                f"ELSE ({ov}) * 1.0 / ((?) + ({dc}) - ({ov})) END"
            )
            return {"ov": ov, "dc": dc, "jaccard_where": jaccard_where,
                    "jaccard_sim": jaccard_sim, "hash_col": hash_col}

        # —— sim_expr args（出现在 SELECT 里，先于 WHERE）——
        #   sim_expr 有 hash_value 时: "CASE WHEN hash=? THEN 1.0 ELSE jaccard_sim END AS sim_val"
        #     hash×1 + jaccard_sim(q_count×2 + ov×3)
        #   无 hash_value: "(jaccard_sim) AS sim_val"
        #     q_count×2 + ov×3
        def _build_sim_args() -> List[Any]:
            a: List[Any] = []
            if hash_value:
                a.append(hash_value)          # CASE WHEN hash=?
            if tokens:
                a.append(q_count)              # CASE WHEN 分母 q_count
                a.extend(tokens)              # CASE WHEN 分母 ov (×8)
                a.extend(tokens)              # ELSE 分子 ov (×8)
                a.append(q_count)              # ELSE 分母 q_count
                a.extend(tokens)              # ELSE 分母 ov (×8)
            return a

        # —— unified_where args（出现在 WHERE 里，后于 SELECT）——
        #   hash 精确命中 OR jaccard≥threshold 按实际子句数注入
        def _build_unified_where_args() -> List[Any]:
            a: List[Any] = []
            if hash_value:
                a.append(hash_value)            # hash_col = ?
            if tokens:
                a.extend(tokens)                # jaccard_where ov (×8)
                a.append(q_count)                # jaccard_where q_count
            return a

        def _build_unified_where(tok_col: str, hash_col: str) -> str:
            e = _build_sql_exprs(tok_col, hash_col)
            if hash_value and tokens:
                return f"({hash_col} = ?) OR ({e['jaccard_where']})"
            if hash_value:
                return f"({hash_col} = ?)"
            return e['jaccard_where']

        best_row: Optional[sqlite3.Row] = None

        # —— 主路径：FTS 预过滤 + 统一 WHERE + sim 列内联（m. 前缀）——
        if self.fts_enabled and tokens:
            try:
                e = _build_sql_exprs('m.tok', 'm.hash')
                sim_expr = (f"CASE WHEN m.hash = ? THEN 1.0 ELSE ({e['jaccard_sim']}) END AS sim_val"
                            if hash_value else f"({e['jaccard_sim']}) AS sim_val")
                unified_where = _build_unified_where('m.tok', 'm.hash')
                fts_expr = " OR ".join(f'"{t}"' for t in tokens[:16])
                sql = ("SELECT m.*, " + sim_expr + " FROM mem_fts "
                       "JOIN memories m ON m.uid=mem_fts.uid "
                       "WHERE mem_fts MATCH ? ")
                # Args 严格按 SQL 文本从左到右顺序:
                #   [sim_expr args] + [MATCH ?] + [category ?] + [unified_where args]
                fts_args: List[Any] = _build_sim_args()
                fts_args.append(fts_expr)                  # WHERE mem_fts MATCH ?
                if category:
                    sql += "AND m.category=? "
                    fts_args.append(category)               # WHERE m.category=?
                sql += f"AND ({unified_where}) ORDER BY sim_val DESC LIMIT 1"
                fts_args.extend(_build_unified_where_args()) # WHERE unified_where args
                row = self._conn.execute(sql, fts_args).fetchone()
                if row:
                    best_row = row
            except sqlite3.Error:
                pass

        # —— 降级路径：单表 memories（无 JOIN，不需要 m. 前缀）——
        if best_row is None:
            try:
                e = _build_sql_exprs('tok', 'hash')
                sim_expr = (f"CASE WHEN hash = ? THEN 1.0 ELSE ({e['jaccard_sim']}) END AS sim_val"
                            if hash_value else f"({e['jaccard_sim']}) AS sim_val")
                unified_where = _build_unified_where('tok', 'hash')
                sql = "SELECT *, " + sim_expr + " FROM memories WHERE "
                # Args 严格按 SQL 文本从左到右顺序:
                #   [sim_expr args] + [category ?] + [unified_where args]
                fb_args: List[Any] = _build_sim_args()
                where_clauses: List[str] = []
                if category:
                    where_clauses.append("category=?")
                    fb_args.append(category)               # WHERE category=?
                where_clauses.append(f"({unified_where})")
                sql += " AND ".join(where_clauses)
                sql += " ORDER BY sim_val DESC LIMIT 1"
                fb_args.extend(_build_unified_where_args()) # WHERE unified_where args
                row = self._conn.execute(sql, fb_args).fetchone()
                if row:
                    best_row = row
            except sqlite3.Error:
                return None

        if best_row is None:
            return None

        return best_row, float(best_row["sim_val"] or 0.0)

    def update_text(self, uid: str, text: str, tok: str, importance: float) -> None:
        try:
            self._conn.execute(
                "UPDATE memories SET text=?, tok=?, importance=?, updated=?, accessed=accessed+1 WHERE uid=?",
                (text, tok, importance, now_iso(), uid),
            )
            if self.fts_enabled:
                self._conn.execute("DELETE FROM mem_fts WHERE uid=?", (uid,))
                self._conn.execute("INSERT INTO mem_fts(tok, uid) VALUES(?,?)", (tok, uid))
            self._conn.commit()
        except sqlite3.Error as exc:
            self._conn.rollback()
            raise StoreError(f"更新记忆失败: {exc}") from exc

    def touch(self, uid: str) -> None:
        try:
            self._conn.execute(
                "UPDATE memories SET accessed=accessed+1, updated=? WHERE uid=?", (now_iso(), uid))
            self._conn.commit()
        except sqlite3.Error:
            self._conn.rollback()

    # -- 检索 ----------------------------------------------------------
    def search(self, query: str, top_k: int, category: Optional[str] = None) -> List[Tuple[sqlite3.Row, float]]:
        tokens = tokenize(query)[:32]
        if not tokens:
            return []
        limit = max(1, top_k * 4)
        if self.fts_enabled:
            expr = " OR ".join(f'"{t}"' for t in tokens)
            sql = ("SELECT m.*, bm25(mem_fts) AS rank FROM mem_fts "
                   "JOIN memories m ON m.uid=mem_fts.uid WHERE mem_fts MATCH ? ")
            args: List[Any] = [expr]
            if category:
                sql += "AND m.category=? "
                args.append(category)
            sql += "ORDER BY rank LIMIT ?"
            args.append(limit)
            try:
                rows = self._conn.execute(sql, args).fetchall()
                return [(row, 1.0 / (1.0 + abs(float(row["rank"] or 0.0)))) for row in rows]
            except sqlite3.Error:
                pass  # FTS 查询失败则走降级路径
        like_clauses = " OR ".join("text LIKE ?" for _ in tokens)
        sql = f"SELECT * FROM memories WHERE ({like_clauses}) "
        args = [f"%{t}%" for t in tokens]
        if category:
            sql += "AND category=? "
            args.append(category)
        sql += "ORDER BY updated DESC LIMIT ?"
        args.append(limit)
        rows = self._conn.execute(sql, args).fetchall()
        return [(row, 0.5) for row in rows]

    # -- 维护 ----------------------------------------------------------
    def prune(self, retention_days: int, max_rows: int) -> List[sqlite3.Row]:
        cutoff = datetime.now().timestamp() - max(1, retention_days) * 86400
        removed: List[sqlite3.Row] = []
        rows = self._conn.execute("SELECT * FROM memories ORDER BY updated ASC, id ASC").fetchall()
        kept: List[sqlite3.Row] = []
        for row in rows:
            if parse_iso(row["updated"]).timestamp() < cutoff:
                removed.append(row)
            else:
                kept.append(row)
        if max_rows > 0 and len(kept) > max_rows:
            overflow = len(kept) - max_rows
            removed.extend(kept[:overflow])
        try:
            for row in removed:
                self._conn.execute("DELETE FROM memories WHERE uid=?", (row["uid"],))
                if self.fts_enabled:
                    self._conn.execute("DELETE FROM mem_fts WHERE uid=?", (row["uid"],))
            self._conn.commit()
        except sqlite3.Error as exc:
            self._conn.rollback()
            raise StoreError(f"裁剪记忆失败: {exc}") from exc
        return removed

    def count(self) -> int:
        row = self._conn.execute("SELECT COUNT(*) AS c FROM memories").fetchone()
        return int(row["c"]) if row else 0

    def categories(self) -> List[Dict[str, Any]]:
        rows = self._conn.execute(
            "SELECT category, COUNT(*) AS c FROM memories GROUP BY category ORDER BY c DESC").fetchall()
        return [{"category": r["category"], "count": r["c"]} for r in rows]

    def close(self) -> None:
        with self._lock:
            for conn in self._conns:
                try:
                    conn.close()
                except sqlite3.Error:
                    pass
            self._conns.clear()
            self._local = threading.local()
        # 所有连接关闭后用独立短连接做 TRUNCATE checkpoint——此时没有读者 pin 住 WAL，
        # 能安全截断 .wal 文件，避免下次启动仍携带大 WAL 拖慢首个 checkpoint。
        self._checkpoint("TRUNCATE")


class MemoryManager:
    """统一入口：写入去重、跨层召回、巩固与统计。"""

    def __init__(self, config: Config):
        self.config = config
        mem = config.section("memory")
        root = config.home / "memories"
        root.mkdir(parents=True, exist_ok=True)
        limits = mem.get("frozen_limits", {})
        self.frozen = FrozenMemory(root / "MEMORY.md", int(limits.get("memory", 2200)))
        self.user = FrozenMemory(root / "USER.md", int(limits.get("user", 1375)))
        self.hot = HotMemory(int(mem.get("hot_max_items", 200)))
        self.warm = WarmStore(config.home / "memory.db")
        self.recall_top_k = int(mem.get("recall_top_k", 5))
        self.dedup_threshold = float(mem.get("dedup_threshold", 0.92))
        self.dedup_scan = max(1, int(mem.get("dedup_scan", 200)))
        self.archive_path = root / "archive.md"

        # dedup_scan TTL 合并器：同 (category, tokens_signature) 在短窗口内
        # 的 burst add 共享同一次 FTS 查询结果，避免 N 次同构扫描。
        # 用 self._dedup_lock 保护 check+set 原子性（experience 18207 教训）：
        # 检查 TTL 是否过期 和 写入新缓存项 必须在同一锁内完成。
        self._dedup_lock = threading.RLock()
        self._dedup_ttl_ms = int(mem.get("dedup_ttl_ms", 100))
        # {cache_key: (timestamp_ms, [rows snapshot])}
        self._dedup_cache: Dict[Tuple[str, str], Tuple[float, List[Any]]] = {}

    def _get_cached_candidates(self, category: str, tokens: List[str]) -> Optional[List[Any]]:
        """TTL 合并器：同 (category, top-6-tokens-signature) 内 100ms 复用 FTS 结果。"""
        if self._dedup_ttl_ms <= 0:
            return None
        # key 用 top-6 token 排序后的签名——既能区分不同 query，又不会因为
        # 微小的 token 顺序差异导致 cache miss（tokens 本身是无序的 set）
        key = (category, sha_text("|".join(sorted(tokens[:6])))[:16])
        now_ms = time.perf_counter() * 1000
        with self._dedup_lock:
            cached = self._dedup_cache.get(key)
            if cached and now_ms - cached[0] < self._dedup_ttl_ms:
                return cached[1]
            return None

    def _put_cached_candidates(self, category: str, tokens: List[str],
                                 rows: List[Any]) -> None:
        key = (category, sha_text("|".join(sorted(tokens[:6])))[:16])
        now_ms = time.perf_counter() * 1000
        with self._dedup_lock:
            # 清理过期项（简单 LRU：超过 2x TTL 的直接丢）
            keys = list(self._dedup_cache.keys())
            for k in keys:
                if now_ms - self._dedup_cache[k][0] > self._dedup_ttl_ms * 2:
                    self._dedup_cache.pop(k, None)
            self._dedup_cache[key] = (now_ms, rows)

    # -- 写入 ----------------------------------------------------------
    def add(self, text: str, level: MemoryLevel | str = MemoryLevel.WARM,
            category: str = "experience", importance: float = 0.5,
            quality: float = 0.0, tags: Iterable[str] = ()) -> Dict[str, Any]:
        text = (text or "").strip()
        if not text:
            return {"action": "skipped", "reason": "empty"}
        level = MemoryLevel(level) if not isinstance(level, MemoryLevel) else level
        category = category or "experience"
        tag_text = ",".join(sorted({str(t) for t in tags if t}))

        if level == MemoryLevel.FROZEN:
            self.frozen.append(f"[{category}] {text}")
            return {"action": "created", "level": "frozen", "uid": sha_text(text)[:16]}
        if level == MemoryLevel.HOT:
            uid = self.hot.add(text, category, importance)
            return {"action": "created", "level": "hot", "uid": uid}
        if level in (MemoryLevel.COLD, MemoryLevel.GRAPH):
            level = MemoryLevel.WARM  # 冷记忆/图谱由技能库与关系索引托管，此处统一落到温层

        hash_value = sha_text(f"{category}:{text}")
        tokens = tokenize(text)
        # —— 单 SQL 合并精确 hash 命中 + jaccard 语义命中 ——
        # 覆盖旧 add() 上的两次 round-trip（find_by_hash → find_best_duplicate）
        # TTL cache 在 SQL 查询层面复用（同 signature 100ms 内共享一次查询）
        dup_result = self._get_cached_candidates(category, tokens)
        if dup_result is None or not isinstance(dup_result, tuple):
            dup_result = self.warm.find_best_duplicate(
                tokens, category, self.dedup_threshold, hash_value=hash_value)
            self._put_cached_candidates(category, tokens, dup_result)

        if dup_result is not None:
            row, sim = dup_result
            # sim=1.0 是 hash 精确命中 → 只 touch 不 merge（文本相同）
            if sim >= 0.999:
                self.warm.touch(row["uid"])
                return {"action": "updated", "level": "warm", "uid": row["uid"],
                        "similarity": 1.0}
            # jaccard 语义命中 → merge 并 update_text
            merged = row["text"] if len(row["text"]) >= len(text) else text
            merged_tokens = tokens if merged == text else tokenize(merged)
            self.warm.update_text(row["uid"], merged, " ".join(merged_tokens),
                                  max(float(row["importance"]), importance))
            return {"action": "updated", "level": "warm", "uid": row["uid"],
                    "similarity": round(sim, 4)}

        uid = sha_text(f"{category}:{text}:{now_iso()}:{uuid.uuid4().hex}")[:16]
        stored_uid, created = self.warm.insert(uid, text, " ".join(tokens), category, tag_text,
                                               importance, quality, hash_value)
        if not created:
            return {"action": "updated", "level": "warm", "uid": stored_uid, "similarity": 1.0}
        # 新数据落库后，dedup_cache 里的候选快照不再包含此行 → 清空
        with self._dedup_lock:
            self._dedup_cache.clear()
        return {"action": "created", "level": "warm", "uid": stored_uid}

    def batch_add(self, items: List[Dict[str, Any]]) -> Dict[str, Any]:
        """批量写入多条温记忆（**单事务**）。

        与逐条 add() 不同，batch_add 跳过逐条 dedup_scan（由调用方
        保证 items 内部已做 jaccard 去重），直接组装 rows 交给
        WarmStore.insert_many 一次性提交，把 N 次磁盘刷盘降到 1 次。

        items 每条字段：text, category, importance, quality, tags（list）。
        """
        if not items:
            return {"created": 0, "updated": 0, "level": "warm"}

        rows: List[Tuple] = []
        # 同批内按 (category, text) 去重：避免调用方漏检导致的同批重复
        seen = set()
        for it in items:
            text = str(it.get("text", "")).strip()
            if not text:
                continue
            category = str(it.get("category", "experience") or "experience")
            key = (category, text)
            if key in seen:
                continue
            seen.add(key)

            tags_list = it.get("tags", ()) or ()
            tok = " ".join(sorted({str(t) for t in tags_list if t}) or tokenize(text))
            tag_text = ",".join(tags_list)
            importance = float(it.get("importance", 0.5))
            quality = float(it.get("quality", 0.0))
            hash_value = sha_text(f"{category}:{text}")
            uid = sha_text(f"{category}:{text}:{hash_value}")[:16]
            rows.append((uid, text, tok, category, tag_text,
                         importance, quality, hash_value))

        if not rows:
            return {"created": 0, "updated": 0, "level": "warm"}

        created, updated = self.warm.insert_many(rows)
        return {"created": created, "updated": updated, "level": "warm",
                "rows_submitted": len(rows)}

    # -- 检索 ----------------------------------------------------------
    def recall(self, query: str, top_k: Optional[int] = None,
               levels: Iterable[MemoryLevel | str] = (MemoryLevel.FROZEN, MemoryLevel.HOT, MemoryLevel.WARM),
               category: Optional[str] = None) -> List[MemoryHit]:
        """跨层召回：FROZEN → HOT → WARM。

        三阶段优化：
        1) **FROZEN/HOT 复用预存 tokens**，不重复分词（CPU 热点消除）
        2) **WARM FTS 取 top_k*2 过采样** + 覆盖率精排（避免 BM25 召回太少让
           低质量层抢位置）
        3) **最终 importance 加权** + 层间截断（同一 uid 跨层出现时取最高分，
           避免重复）
        """
        top_k = top_k or self.recall_top_k
        levels = {MemoryLevel(x) if not isinstance(x, MemoryLevel) else x for x in levels}
        q_tokens = tokenize(query)
        hits: List[MemoryHit] = []

        if MemoryLevel.FROZEN in levels:
            # MEMORY.md + USER.md 行数少（合计 ≤ 33 行），但内容长期稳定，
            # 用一次性分词缓存 + 直接权重加成（冻结提示最可信）
            for line, tokens in self.frozen.lines_with_tokens():
                sim = jaccard(q_tokens, tokens)
                if sim > 0:
                    hits.append(MemoryHit(f"frozen:m", line, MemoryLevel.FROZEN, sim * 1.25))
            for line, tokens in self.user.lines_with_tokens():
                sim = jaccard(q_tokens, tokens)
                if sim > 0:
                    hits.append(MemoryHit(f"frozen:u", line, MemoryLevel.FROZEN, sim * 1.2))

        if MemoryLevel.HOT in levels:
            for item in self.hot.items_with_tokens():
                tokens = item.get("_tokens") or tokenize(item["text"])
                sim = jaccard(q_tokens, tokens)
                if sim > 0:
                    # HOT 是会话内刚处理过的记忆，importance 高
                    score = sim * (0.9 + 0.3 * float(item["importance"]))
                    hits.append(MemoryHit(item["uid"], item["text"], MemoryLevel.HOT,
                                          score, item["category"], float(item["importance"]),
                                          item["updated"]))

        if MemoryLevel.WARM in levels:
            # FTS BM25 取 top_k*2 过采样，确保召回足够候选让精排生效
            rows = self.warm.search(query, top_k * 2, category)
            for row, rank_score in rows:
                doc_tokens = (row["tok"] or "").split() or tokenize(row["text"])
                overlap = self._coverage(q_tokens, doc_tokens)
                # 覆盖率 + BM25 + importance 三维融合
                score = 0.5 * overlap + 0.25 * rank_score + 0.25 * float(row["importance"])
                if score <= 0:
                    continue
                hits.append(MemoryHit(row["uid"], row["text"], MemoryLevel.WARM,
                                      score, row["category"], float(row["importance"]),
                                      row["updated"]))

        # 跨层去重：同一 uid 多层命中取最高分
        best: Dict[str, MemoryHit] = {}
        for h in hits:
            existing = best.get(h.uid)
            if existing is None or h.score > existing.score:
                best[h.uid] = h
        final = sorted(best.values(), key=lambda h: (h.score, h.importance), reverse=True)
        return final[:top_k]

    @staticmethod
    def _coverage(query_tokens: Iterable[str], doc_tokens: Iterable[str]) -> float:
        q, d = set(query_tokens), set(doc_tokens)
        if not q:
            return 0.0
        return len(q & d) / len(q)

    # -- 巩固 ----------------------------------------------------------
    def consolidate(self) -> Dict[str, Any]:
        moved = 0
        for item in self.hot.items():
            self.add(item["text"], MemoryLevel.WARM, item["category"],
                     float(item["importance"]), tags=["consolidated"])
            moved += 1
        self.hot.clear()
        retention = int(self.config.get("memory.warm_retention_days", 180))
        max_rows = int(self.config.get("memory.warm_max_rows", 5000))
        removed = self.warm.prune(retention, max_rows)
        if removed:
            lines = [f"- ({row['category']}) {truncate(row['text'], 200)}" for row in removed]
            header = "\n# 归档（自动裁剪）\n" if not self.archive_path.exists() else "\n"
            with open(self.archive_path, "a", encoding="utf-8", newline="\n") as fh:
                fh.write(header + "\n".join(lines) + "\n")
        return {"hot_to_warm": moved, "pruned": len(removed), "warm_count": self.warm.count()}

    # -- 统计 ----------------------------------------------------------
    def stats(self) -> Dict[str, Any]:
        return {
            "frozen": self.frozen.stats(),
            "user": self.user.stats(),
            "hot_items": len(self.hot),
            "warm_count": self.warm.count(),
            "warm_categories": self.warm.categories(),
            "fts_enabled": self.warm.fts_enabled,
            "db": str(self.warm.db_path),
            "db_kb": round(self.warm.db_path.stat().st_size / 1024, 1) if self.warm.db_path.exists() else 0,
        }

    def recent(self, limit: int = 10) -> List[Dict[str, Any]]:
        rows = self.warm.recent(None, max(1, limit))
        return [{"uid": r["uid"], "text": r["text"], "category": r["category"],
                 "updated": r["updated"], "importance": r["importance"]} for r in rows]

    def close(self) -> None:
        self.warm.close()
