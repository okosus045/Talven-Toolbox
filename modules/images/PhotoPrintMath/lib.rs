use serde::Serialize;
#[derive(Debug, Serialize)]
pub struct Print {
    pub image_pixels: [u32; 2],
    pub print_mm: [f64; 2],
    pub effective_ppi: [f64; 2],
    pub desired_ppi: f64,
    pub required_pixels: [u64; 2],
    pub print_at_target_mm: [f64; 2],
    pub aspect_difference_percent: f64,
}
fn required(v: f64) -> u64 {
    let r = v.round();
    if (v - r).abs() <= 4. * f64::EPSILON * v.abs().max(1.) {
        r.max(1.) as u64
    } else {
        v.ceil().max(1.) as u64
    }
}
pub fn calculate(w: u32, h: u32, pw: f64, ph: f64, ppi: f64) -> Result<Print, String> {
    if w == 0
        || h == 0
        || w > 100000
        || h > 100000
        || [pw, ph, ppi]
            .iter()
            .any(|x| !x.is_finite() || *x < 0.01 || *x > 10000.)
    {
        return Err("Pixels 1–100000; sizes mm and PPI 0.01–10000".into());
    }
    let (iw, ih) = (w as f64, h as f64);
    Ok(Print {
        image_pixels: [w, h],
        print_mm: [pw, ph],
        effective_ppi: [iw * 25.4 / pw, ih * 25.4 / ph],
        desired_ppi: ppi,
        required_pixels: [required(pw / 25.4 * ppi), required(ph / 25.4 * ppi)],
        print_at_target_mm: [iw / ppi * 25.4, ih / ppi * 25.4],
        aspect_difference_percent: ((iw / ih) / (pw / ph) - 1.) * 100.,
    })
}
