use crate::Result;
use std::{
    fs,
    io::{Read, Write},
    path::Path,
};
pub fn read(p: &Path, cap: u64) -> Result<String> {
    let m = fs::symlink_metadata(p)?;
    if m.file_type().is_symlink() || !m.is_file() || m.len() > cap {
        return Err("Select bounded regular UTF-8 file".into());
    }
    let mut b = vec![];
    fs::File::open(p)?.take(cap + 1).read_to_end(&mut b)?;
    if b.len() as u64 > cap {
        return Err("File size limit".into());
    }
    Ok(String::from_utf8(b)?)
}
pub fn write_new(p: &Path, b: &[u8]) -> Result<()> {
    let mut o = fs::OpenOptions::new();
    o.write(true).create_new(true);
    #[cfg(unix)]
    {
        use std::os::unix::fs::OpenOptionsExt;
        o.mode(0o600);
    }
    let mut f = o.open(p)?;
    f.write_all(b)?;
    f.sync_all()?;
    Ok(())
}
