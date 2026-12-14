//! CSV 导出 —— 使用 `csv` crate 手动写 Writer。

use csv::Writer;

/// 导出一条代理所需的元数据载荷（元组形式，便于命令层直接拼）。
///
/// 顺序：(host, "port:protocol", latency_ms, score, country, source)
pub type Row = (String, String, Option<u32>, String, String, String);

/// 生成表头 + 所有行的 CSV 字符串。
///
/// 表头：`host,port,protocol,latency_ms,score,country,source`
///
/// # 参数
/// - `rows` —— 每行：`(host, "port:protocol", latency_ms, score, country, source)`。
/// - `target` —— 这次检查的目标 URL（当前未写入 CSV，作为调用上下文保留）。
pub fn export_csv(rows: &[Row], target: &str) -> String {
    let mut buf = Vec::new();
    {
        let mut wtr = Writer::from_writer(&mut buf);

        // 表头
        wtr.write_record([
            "host",
            "port",
            "protocol",
            "latency_ms",
            "score",
            "country",
            "source",
        ])
        .expect("write header");

        for (host, port_proto, latency, score, country, source) in rows {
            // port_proto 形如 "8080:http"
            let (port, protocol) = port_proto
                .split_once(':')
                .map(|(p, r)| (p.to_string(), r.to_string()))
                .unwrap_or_else(|| (port_proto.clone(), String::new()));

            let lat = latency.map(|v| v.to_string()).unwrap_or_default();

            wtr.write_record([
                host,
                &port,
                &protocol,
                &lat,
                score,
                country,
                source,
            ])
            .expect("write row");
        }

        wtr.flush().expect("flush");
    }

    let s = String::from_utf8(buf).expect("csv should be utf-8");
    let _ = target;
    s
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn writes_header_and_rows() {
        let rows = vec![
            (
                "1.2.3.4".to_string(),
                "8080:http".to_string(),
                Some(123),
                "0.92".to_string(),
                "US".to_string(),
                "free-proxy-list.net".to_string(),
            ),
            (
                "5.6.7.8".to_string(),
                "1080:socks5".to_string(),
                None,
                "0.00".to_string(),
                "CN".to_string(),
                "proxy-scrape".to_string(),
            ),
        ];

        let out = export_csv(&rows, "https://example.com");
        let mut lines = out.lines();
        assert_eq!(
            lines.next().unwrap(),
            "host,port,protocol,latency_ms,score,country,source"
        );
        let r1 = lines.next().unwrap();
        assert!(r1.contains("1.2.3.4"));
        assert!(r1.contains("8080"));
        assert!(r1.contains("123"));
        let r2 = lines.next().unwrap();
        assert!(r2.contains("5.6.7.8"));
        assert!(r2.contains(",socks5,,")); // latency_ms=None → 空
    }

    #[test]
    fn quotes_fields_with_commas() {
        let rows = vec![(
            "host".to_string(),
            "80:http".to_string(),
            Some(10),
            "0.5".to_string(),
            "US, CA".to_string(), // 包含逗号
            "src".to_string(),
        )];
        let out = export_csv(&rows, "");
        // csv crate 会自动把含逗号的字段用引号包起来
        assert!(out.contains("\"US, CA\""));
    }

    #[test]
    fn empty_rows_gives_only_header() {
        let out = export_csv(&[], "");
        assert_eq!(
            out.trim(),
            "host,port,protocol,latency_ms,score,country,source"
        );
    }
}
