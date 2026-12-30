use crate::Result;
pub fn decode(raw: &[u8], requested: &str) -> Result<(String, String)> {
    let encoding = if requested == "auto" {
        if raw.starts_with(&[0xff, 0xfe, 0, 0]) || raw.starts_with(&[0, 0, 0xfe, 0xff]) {
            "utf-32"
        } else if raw.starts_with(&[0xff, 0xfe]) || raw.starts_with(&[0xfe, 0xff]) {
            "utf-16"
        } else if raw.starts_with(&[0xef, 0xbb, 0xbf]) {
            "utf-8-sig"
        } else {
            if raw.contains(&0) {
                return Err("BOM-less NUL bytes; select encoding explicitly".into());
            }
            "utf-8"
        }
    } else {
        requested
    };
    let text = match encoding {
        "utf-8" => String::from_utf8(raw.to_vec()).map_err(|_| "UTF-8 decode failed")?,
        "utf-8-sig" => String::from_utf8(
            raw.strip_prefix(&[0xef, 0xbb, 0xbf])
                .unwrap_or(raw)
                .to_vec(),
        )
        .map_err(|_| "UTF-8 decode failed")?,
        "utf-16" | "utf-16-le" | "utf-16-be" => {
            let (raw, little) = match encoding {
                "utf-16-le" => (raw, true),
                "utf-16-be" => (raw, false),
                _ if raw.starts_with(&[0xff, 0xfe]) => (&raw[2..], true),
                _ if raw.starts_with(&[0xfe, 0xff]) => (&raw[2..], false),
                _ => return Err("UTF-16 requires BOM; choose endianness explicitly".into()),
            };
            if raw.len() % 2 != 0 {
                return Err("Invalid UTF-16 length".into());
            }
            let units = raw
                .chunks_exact(2)
                .map(|p| {
                    if little {
                        u16::from_le_bytes([p[0], p[1]])
                    } else {
                        u16::from_be_bytes([p[0], p[1]])
                    }
                })
                .collect::<Vec<_>>();
            String::from_utf16(&units).map_err(|_| "UTF-16 decode failed")?
        }
        "utf-32" => {
            let (raw, little) = if raw.starts_with(&[0xff, 0xfe, 0, 0]) {
                (&raw[4..], true)
            } else if raw.starts_with(&[0, 0, 0xfe, 0xff]) {
                (&raw[4..], false)
            } else {
                return Err("UTF-32 requires BOM".into());
            };
            if raw.len() % 4 != 0 {
                return Err("Invalid UTF-32 length".into());
            }
            let mut s = String::new();
            for p in raw.chunks_exact(4) {
                let n = if little {
                    u32::from_le_bytes([p[0], p[1], p[2], p[3]])
                } else {
                    u32::from_be_bytes([p[0], p[1], p[2], p[3]])
                };
                s.push(char::from_u32(n).ok_or("Invalid UTF-32 codepoint")?);
            }
            s
        }
        "cp1251" | "cp1252" => {
            if raw.iter().any(|b| {
                if encoding == "cp1251" {
                    *b == 0x98
                } else {
                    matches!(*b, 0x81 | 0x8d | 0x8f | 0x90 | 0x9d)
                }
            }) {
                return Err("Undefined legacy encoding byte".into());
            }
            let e = if encoding == "cp1251" {
                encoding_rs::WINDOWS_1251
            } else {
                encoding_rs::WINDOWS_1252
            };
            e.decode_without_bom_handling_and_without_replacement(raw)
                .ok_or("Legacy encoding decode failed")?
                .into_owned()
        }
        "latin-1" => raw.iter().map(|b| char::from(*b)).collect(),
        _ => return Err("Unsupported encoding".into()),
    };

    Ok((text, encoding.into()))
}
