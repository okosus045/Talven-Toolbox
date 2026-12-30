use serde::Serialize;
#[derive(Debug, Serialize, PartialEq, Eq)]
pub struct Aspect {
    pub source: [u32; 2],
    pub target: [u32; 2],
    pub exact_ratio: [u32; 2],
    pub contain: [u32; 2],
    pub cover: [u32; 2],
    pub pad: [u32; 4],
    pub trim: [u32; 4],
    pub integer_scale: Option<u32>,
}
fn gcd(mut a: u32, mut b: u32) -> u32 {
    while b != 0 {
        (a, b) = (b, a % b);
    }
    a
}
pub fn plan(w: u32, h: u32, tw: u32, th: u32) -> Result<Aspect, String> {
    if [w, h, tw, th].iter().any(|&v| v == 0 || v > 32768) {
        return Err("Dimensions must be 1–32768".into());
    }
    let (w64, h64, tw64, th64) = (w as u64, h as u64, tw as u64, th as u64);
    let (contain, cover) = if tw64 * h64 <= th64 * w64 {
        (
            [tw, ((tw64 * h64 / w64) as u32).max(1)],
            [((th64 * w64).div_ceil(h64)) as u32, th],
        )
    } else {
        (
            [((th64 * w64 / h64) as u32).max(1), th],
            [tw, ((tw64 * h64).div_ceil(w64)) as u32],
        )
    };
    let (dx, dy) = (tw - contain[0], th - contain[1]);
    let (cx, cy) = (cover[0] - tw, cover[1] - th);
    let g = gcd(w, h);
    let s = (tw / w).min(th / h);
    Ok(Aspect {
        source: [w, h],
        target: [tw, th],
        exact_ratio: [w / g, h / g],
        contain,
        cover,
        pad: [dx / 2, dy / 2, dx - dx / 2, dy - dy / 2],
        trim: [cx / 2, cy / 2, cx - cx / 2, cy - cy / 2],
        integer_scale: (s > 0).then_some(s),
    })
}
