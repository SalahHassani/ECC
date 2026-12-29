//! Batch metadata only. One response per prefiltered relative path.
#![forbid(unsafe_code)]
use std::fs;
use std::io::{self, BufRead, Write};
use std::os::unix::fs::MetadataExt;
use std::path::{Component, Path};

fn stamp(path: &Path) -> io::Result<String> {
    if path
        .components()
        .any(|c| !matches!(c, Component::Normal(_)))
    {
        return Err(io::ErrorKind::InvalidInput.into());
    }
    for parent in path
        .ancestors()
        .skip(1)
        .filter(|p| !p.as_os_str().is_empty())
    {
        if !fs::symlink_metadata(parent)?.is_dir() {
            return Ok("-".into());
        }
    }
    let m = fs::symlink_metadata(path)?;
    if !m.is_file() {
        return Ok("-".into());
    }
    let ns = |seconds: i64, nanos: i64| i128::from(seconds) * 1_000_000_000 + i128::from(nanos);
    Ok(format!(
        "{}:{}:{}:{}",
        m.ino(),
        m.size(),
        ns(m.mtime(), m.mtime_nsec()),
        ns(m.ctime(), m.ctime_nsec())
    ))
}

fn main() -> io::Result<()> {
    let mut out = io::BufWriter::new(io::stdout().lock());
    writeln!(out, "ecc-scan-v1")?;
    for line in io::stdin().lock().lines() {
        match stamp(Path::new(&line?)) {
            Ok(s) => writeln!(out, "{s}")?,
            Err(e) if e.kind() == io::ErrorKind::NotFound => writeln!(out, "-")?,
            Err(e) => return Err(e),
        }
    }
    out.flush()
}

#[cfg(test)]
mod tests {
    use super::*;
    #[test]
    fn rejects_escape() {
        for p in ["/etc/passwd", "../Cargo.toml", "a/../b"] {
            assert!(stamp(Path::new(p)).is_err());
        }
    }
    #[test]
    fn only_regular_files() {
        assert_eq!(stamp(Path::new("src")).unwrap(), "-");
        assert_eq!(
            stamp(Path::new("Cargo.toml")).unwrap().split(':').count(),
            4
        );
    }
}
