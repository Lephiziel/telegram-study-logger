//! Small, versioned C interface for the pinned upstream TinyASR implementation.
//! Calls on one handle are serialized by Python; no audio or network I/O here.
use std::ffi::{CStr, CString, c_char};
use std::fmt::Write;
use std::panic::{AssertUnwindSafe, catch_unwind};
use tinyasr::{Models, Transcription, Vad, VadState, lid};

pub struct Engine {
    asr: Models,
    lid: lid::Model,
    vad: Vad,
    output: CString,
}

fn quote(s: &str) -> String {
    let mut out = String::from("\"");
    for c in s.chars() {
        match c {
            '"' => out.push_str("\\\""),
            '\\' => out.push_str("\\\\"),
            c if c < ' ' => { write!(out, "\\u{:04x}", c as u32).unwrap(); }
            c => out.push(c),
        }
    }
    out.push('"');
    out
}

unsafe fn text<'a>(p: *const c_char) -> Result<&'a str, &'static str> {
    if p.is_null() { return Err("MissingArgument"); }
    unsafe { CStr::from_ptr(p) }.to_str().map_err(|_| "InvalidUTF8")
}

#[unsafe(no_mangle)]
pub extern "C" fn tgstudy_asr_api() -> u32 { 1 }

#[unsafe(no_mangle)]
pub unsafe extern "C" fn tgstudy_asr_new(
    asr: *const c_char, vad: *const c_char, lid: *const c_char,
    threads: u32, error: *mut c_char, error_len: usize,
) -> *mut Engine {
    let result = catch_unwind(AssertUnwindSafe(|| -> Result<Engine, String> {
        let asr_path = unsafe { text(asr) }.map_err(str::to_string)?;
        let vad_path = unsafe { text(vad) }.map_err(str::to_string)?;
        let lid_path = unsafe { text(lid) }.map_err(str::to_string)?;
        let bytes = std::fs::read(vad_path).map_err(|_| "VADFileUnreadable")?;
        let mut asr = Models::load_file(asr_path, vad_path).map_err(str::to_string)?;
        asr.set_threads(threads.max(1) as usize);
        let mut lid = lid::Model::from_file(lid_path).map_err(str::to_string)?;
        lid.set_threads(threads.max(1) as usize);
        lid.set_vad(&bytes).map_err(str::to_string)?;
        let vad = Vad::from_onnx(&bytes).map_err(str::to_string)?;
        Ok(Engine { asr, lid, vad, output: CString::new("{}").unwrap() })
    }));
    match result {
        Ok(Ok(e)) => Box::into_raw(Box::new(e)),
        failed => {
            let message = match failed {
                Ok(Err(s)) => s,
                _ => "TinyASRInitializationPanic".to_string(),
            };
            if !error.is_null() && error_len > 0 {
                let bytes = message.as_bytes();
                let count = bytes.len().min(error_len - 1);
                unsafe {
                    std::ptr::copy_nonoverlapping(bytes.as_ptr(), error as *mut u8, count);
                    *error.add(count) = 0;
                }
            }
            std::ptr::null_mut()
        }
    }
}

fn speech(engine: &Engine, audio: &[f32]) -> String {
    let mut state = VadState::new();
    let (mut start, mut quiet) = (None, None);
    let mut ranges = Vec::new();
    for (index, chunk) in audio.chunks(512).enumerate() {
        let at = index * 512;
        let mut padded = [0.0; 512];
        padded[..chunk.len()].copy_from_slice(chunk);
        let p = engine.vad.chunk(&mut state, &padded);
        match start {
            None if p >= 0.5 => { start = Some(at); quiet = None; }
            Some(_) if p >= 0.35 => quiet = None,
            Some(s) => {
                let q = *quiet.get_or_insert(at);
                if at + 512 - q >= 1600 {
                    if q - s >= 4000 { ranges.push((s, q)); }
                    start = None; quiet = None;
                }
            }
            _ => {}
        }
    }
    if let Some(s) = start {
        let end = quiet.unwrap_or(audio.len());
        if end - s >= 4000 { ranges.push((s, end)); }
    }
    let mut out = String::from("[");
    for (i, (start, end)) in ranges.iter().enumerate() {
        if i > 0 { out.push(','); }
        write!(out, "{{\"start\":{start},\"end\":{end}}}").unwrap();
    }
    out.push(']'); out
}

fn recognize(engine: &Engine, audio: &[f32], language: &str, beam: usize) -> Result<String, String> {
    let mut decoder = Transcription::new(&engine.asr, language, beam.clamp(1, 16))?;
    let mut words = Vec::new();
    for chunk in audio.chunks(16_000) {
        decoder.push(chunk);
        for piece in decoder.by_ref() { words.extend(piece); }
    }
    decoder.finish();
    for piece in decoder { words.extend(piece); }
    let mut out = String::from("[");
    for (i, word) in words.iter().enumerate() {
        if !word.start.is_finite() || !word.end.is_finite() { return Err("InvalidWordTimestamp".into()); }
        if i > 0 { out.push(','); }
        write!(out, "{{\"text\":{},\"start\":{},\"end\":{},\"join\":{}}}",
            quote(&word.text), word.start, word.end, word.join).unwrap();
    }
    out.push(']'); Ok(out)
}

#[unsafe(no_mangle)]
pub unsafe extern "C" fn tgstudy_asr_call(
    engine: *mut Engine, operation: u32, pcm: *const f32, samples: usize,
    language: *const c_char, beam: u32,
) -> *const c_char {
    if engine.is_null() || (pcm.is_null() && samples != 0) { return std::ptr::null(); }
    let engine = unsafe { &mut *engine };
    let result = catch_unwind(AssertUnwindSafe(|| -> Result<String, String> {
        let audio = if samples == 0 { &[] } else { unsafe { std::slice::from_raw_parts(pcm, samples) } };
        if audio.iter().any(|x| !x.is_finite()) { return Err("InvalidAudioSamples".into()); }
        match operation {
            0 => Ok(speech(engine, audio)),
            1 => {
                let probs = engine.lid.predict_parallel(audio, lid::Mode::Fast);
                let mut out = String::from("[");
                for (i, (lang, p)) in engine.lid.languages().iter().zip(probs).enumerate() {
                    if !p.is_finite() { return Err("InvalidLanguageProbability".into()); }
                    if i > 0 { out.push(','); }
                    write!(out, "[{},{}]", quote(lang), p).unwrap();
                }
                out.push(']'); Ok(out)
            }
            2 => recognize(engine, audio, unsafe { text(language) }.map_err(str::to_string)?, beam as usize),
            3 => Ok(format!("[{}]", engine.asr.langs().iter().map(|s| quote(s)).collect::<Vec<_>>().join(","))),
            _ => Err("UnknownOperation".into()),
        }
    }));
    let output = match result {
        Ok(Ok(s)) => s,
        Ok(Err(s)) => format!("{{\"error\":{}}}", quote(&s)),
        Err(_) => "{\"error\":\"TinyASRInferencePanic\"}".to_string(),
    };
    engine.output = CString::new(output).unwrap();
    engine.output.as_ptr()
}

#[unsafe(no_mangle)]
pub unsafe extern "C" fn tgstudy_asr_free(engine: *mut Engine) {
    if !engine.is_null() { drop(unsafe { Box::from_raw(engine) }); }
}

#[cfg(test)]
mod tests {
    use super::*;
    #[test]
    fn json_escaping_handles_controls_and_both_alphabets() {
        assert_eq!(quote("Hi\n\"привет\"\u{0}\\"), "\"Hi\\u000a\\\"привет\\\"\\u0000\\\\\"");
    }
}
