//! A read-only file mapped into memory, so that every application the input
//! method is loaded into shares one copy of the model.

use std::path::Path;

pub enum Bytes {
    Owned(Vec<u8>),
    Mapped(Map),
}

pub struct Map {
    start: *const u8,
    len: usize,
}

// Safe: the pages are read-only for as long as the map lives.
unsafe impl Send for Map {}
unsafe impl Sync for Map {}

impl Bytes {
    /// Map `path`, or read it when mapping is not possible.
    pub fn open(path: &Path) -> std::io::Result<Bytes> {
        let file = std::fs::File::open(path)?;
        let len = file.metadata()?.len() as usize;
        if len > 0 {
            if let Some(start) = map(&file, len) {
                return Ok(Bytes::Mapped(Map { start, len }));
            }
        }
        Ok(Bytes::Owned(std::fs::read(path)?))
    }
}

impl std::ops::Deref for Bytes {
    type Target = [u8];
    fn deref(&self) -> &[u8] {
        match self {
            Bytes::Owned(v) => v,
            // Safe: `map` returned `len` readable bytes at `start`.
            Bytes::Mapped(m) => unsafe { std::slice::from_raw_parts(m.start, m.len) },
        }
    }
}

#[cfg(unix)]
fn map(file: &std::fs::File, len: usize) -> Option<*const u8> {
    use std::os::fd::AsRawFd;
    extern "C" {
        fn mmap(at: *mut u8, len: usize, protection: i32, flags: i32, fd: i32, offset: i64) -> *mut u8;
    }
    const PROT_READ: i32 = 1;
    const MAP_PRIVATE: i32 = 2;
    // Safe: a new private read-only mapping of an open file.
    let start = unsafe { mmap(std::ptr::null_mut(), len, PROT_READ, MAP_PRIVATE, file.as_raw_fd(), 0) };
    (start as isize != -1).then_some(start as *const u8)
}

#[cfg(unix)]
impl Drop for Map {
    fn drop(&mut self) {
        extern "C" {
            fn munmap(at: *mut u8, len: usize) -> i32;
        }
        // Safe: exactly the range `mmap` returned.
        unsafe { munmap(self.start as *mut u8, self.len) };
    }
}

#[cfg(windows)]
#[link(name = "kernel32")]
extern "system" {
    fn CreateFileMappingW(file: *mut u8, attributes: *mut u8, protect: u32, high: u32, low: u32, name: *const u16) -> *mut u8;
    fn MapViewOfFile(mapping: *mut u8, access: u32, high: u32, low: u32, len: usize) -> *mut u8;
    fn UnmapViewOfFile(at: *const u8) -> i32;
    fn CloseHandle(handle: *mut u8) -> i32;
}

#[cfg(windows)]
fn map(file: &std::fs::File, len: usize) -> Option<*const u8> {
    use std::os::windows::io::AsRawHandle;
    const PAGE_READONLY: u32 = 2;
    const FILE_MAP_READ: u32 = 4;
    // Safe: the view keeps the mapping alive after its handle is closed.
    unsafe {
        let mapping = CreateFileMappingW(file.as_raw_handle() as *mut u8, std::ptr::null_mut(), PAGE_READONLY, 0, 0, std::ptr::null());
        if mapping.is_null() {
            return None;
        }
        let start = MapViewOfFile(mapping, FILE_MAP_READ, 0, 0, len);
        CloseHandle(mapping);
        (!start.is_null()).then_some(start as *const u8)
    }
}

#[cfg(windows)]
impl Drop for Map {
    fn drop(&mut self) {
        // Safe: the address `MapViewOfFile` returned.
        unsafe { UnmapViewOfFile(self.start) };
    }
}
