//! Core of the Hangul auto-spacing input method.
//!
//! * `composer` / `layout` — Hangul composition from key presses.
//! * `spacing` — the spacing engine: character tagger, dictionary and rules.
//! * `session` — the IME state machine every platform front end drives.
//! * `ffi` — C ABI for Swift (macOS/iOS) and other native front ends.
//!
//! Nothing here logs, stores or transmits typed text.

pub mod composer;
pub mod ffi;
pub mod jamo;
pub mod layout;
pub mod romanize;
pub mod session;
pub mod spacing;

pub use session::{Backend, Key, Options, Output, Session, SpaceInConversion};
pub use spacing::Engine;
