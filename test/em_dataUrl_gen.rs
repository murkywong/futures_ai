
use ab_glyph::ScaleFont;
use std::{fs, io::Cursor, path::Path};
use ab_glyph::{Font, FontArc, PxScale};
use base64::{engine::general_purpose::STANDARD, Engine};
use image::{ImageFormat, Rgba, RgbaImage};
use imageproc::drawing::draw_text_mut;
use rand::{rngs::StdRng, RngExt, SeedableRng};
use serde::Serialize;
use sha2::{Digest, Sha256};

pub const CANVAS_W: u32 = 100;
pub const CANVAS_H: u32 = 100;
pub const HASH_LENGTH: usize = 32;

#[derive(Serialize)]
pub struct TextMetrics {
    pub width: f64,
    #[serde(rename = "actualBoundingBoxAscent")]
    pub ascent: f64,
    #[serde(rename = "actualBoundingBoxDescent")]
    pub descent: f64,
}

#[derive(Serialize)]
pub struct ImageStats {
    pub r_mean: u8,
    pub g_mean: u8,
    pub b_mean: u8,
    pub a_mean: u8,
    #[serde(rename = "sampleCount")]
    pub sample_count: usize,
}

#[derive(Serialize)]
pub struct CanvasFingerprint {
    pub width: u32,
    pub height: u32,
    #[serde(rename = "dataURL")]
    pub data_url: String,
    #[serde(rename = "textMetrics")]
    pub text_metrics: TextMetrics,
    #[serde(rename = "imageStats")]
    pub image_stats: ImageStats,
}

#[derive(Serialize)]
pub struct FingerprintResult {
    #[serde(rename = "canvasFingerprint")]
    pub canvas_fingerprint: CanvasFingerprint,
}

pub fn load_font(font_path: Option<&str>) -> FontArc {
    let candidates = [
        font_path.map(Path::new).map(Path::to_path_buf),
        Some(Path::new(r"C:\Windows\Fonts\arial.ttf").to_path_buf()),
        Some(Path::new("/usr/share/fonts/truetype/msttcorefonts/Arial.ttf").to_path_buf()),
        Some(Path::new("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf").to_path_buf()),
    ];

    for path in candidates.into_iter().flatten() {
        if let Ok(bytes) = fs::read(path) {
            if let Ok(font) = FontArc::try_from_vec(bytes) {
                return font;
            }
        }
    }

    panic!("无法加载字体，请指定有效的 font_path");
}

pub fn clamp_color(v: i32) -> u8 {
    v.clamp(0, 255) as u8
}

pub fn random_alpha(rng: &mut StdRng, min: f64, max: f64) -> u8 {
    (255.0 * rng.random_range(min..=max)) as u8
}

pub fn alpha_composite(dst: Rgba<u8>, src: Rgba<u8>) -> Rgba<u8> {
    let sa = src[3] as f64 / 255.0;
    let da = dst[3] as f64 / 255.0;
    let out_a = sa + da * (1.0 - sa);

    if out_a <= 0.0 {
        return Rgba([0, 0, 0, 0]);
    }

    let mut out = [0u8; 4];

    for i in 0..3 {
        let value = (src[i] as f64 * sa + dst[i] as f64 * da * (1.0 - sa)) / out_a;
        out[i] = value.round().clamp(0.0, 255.0) as u8;
    }

    out[3] = (out_a * 255.0).round() as u8;
    Rgba(out)
}

pub fn canvas_key_from_obj(obj: &FingerprintResult) -> String {
    let json = serde_json::to_string(obj).unwrap();
    let hash = Sha256::digest(json.as_bytes());
    let hex = hash.iter().map(|b| format!("{:02x}", b)).collect::<String>();
    hex[..HASH_LENGTH].to_string()
}

pub fn generate_random_canvas_dataurl(
    seed: Option<u64>,
    font_path: Option<&str>,
    noise_level: i32,
    jitter_px: f64,
    vary_gradient: bool,
) -> (FingerprintResult, String) {
    let mut rng = match seed {
        Some(s) => StdRng::seed_from_u64(s),
        None => {
            let mut source_rng = rand::rng();
            StdRng::from_rng(&mut source_rng)
        }
    };

    let mut img = RgbaImage::from_pixel(CANVAS_W, CANVAS_H, Rgba([255, 255, 255, 0]));

    // 1. 绘制矩形
    let base = [255i32, 102, 0];
    let rect_color = Rgba([
        clamp_color(base[0] + rng.random_range(-5..=5)),
        clamp_color(base[1] + rng.random_range(-5..=5)),
        clamp_color(base[2] + rng.random_range(-5..=5)),
        255,
    ]);

    for y in 1..=21 {
        for x in 25..=57 {
            img.put_pixel(x, y, rect_color);
        }
    }

    // 2. 加载字体
    let font = load_font(font_path);
    let scale = PxScale::from(14.0);
    let text1 = "Browser";
    let text2 = "Fingerprint";

    let j1x = rng.random_range(-jitter_px..=jitter_px);
    let j1y = rng.random_range(-jitter_px..=jitter_px);
    let j2x = rng.random_range(-jitter_px..=jitter_px);
    let j2y = rng.random_range(-jitter_px..=jitter_px);

    let a1 = random_alpha(&mut rng, 0.95, 1.0);
    let a2 = random_alpha(&mut rng, 0.65, 0.75);

    draw_text_mut(&mut img, Rgba([0, 102, 153, a1]), (2.0 + j1x).round() as i32, (15.0 + j1y).round() as i32, scale, &font, text1);
    draw_text_mut(&mut img, Rgba([102, 204, 0, a2]), (4.0 + j2x).round() as i32, (17.0 + j2y).round() as i32, scale, &font, text2);

    // 3. 绘制半透明圆形
    let r = 25.0 + rng.random_range(-0.7..=0.7);
    let alpha_circle = random_alpha(&mut rng, 0.45, 0.55);
    let circle_color = Rgba([255, 0, 0, alpha_circle]);

    for y in 0..CANVAS_H {
        for x in 0..CANVAS_W {
            let dx = x as f64 + 0.5 - 50.0;
            let dy = y as f64 + 0.5 - 50.0;

            if dx * dx + dy * dy <= r * r {
                let old = *img.get_pixel(x, y);
                img.put_pixel(x, y, alpha_composite(old, circle_color));
            }
        }
    }

    // 4. 绘制渐变矩形
    let (left_r, right_b) = if vary_gradient {
        (
            (255.0 * rng.random_range(0.95..=1.0)) as i32,
            (255.0 * rng.random_range(0.95..=1.0)) as i32,
        )
    } else {
        (255, 255)
    };

    for x in 0..CANVAS_W {
        let ratio = x as f64 / (CANVAS_W - 1) as f64;
        let color = Rgba([
            (left_r as f64 * (1.0 - ratio)) as u8,
            0,
            (right_b as f64 * ratio) as u8,
            255,
        ]);

        for y in 80..90 {
            img.put_pixel(x, y, color);
        }
    }

    // 5. 添加外围随机噪声
    for y in 0..CANVAS_H {
        for x in 0..CANVAS_W {
            let dx = x as i32 - 50;
            let dy = y as i32 - 50;

            if dx * dx + dy * dy > 12 * 12 && rng.random_bool(0.02) {
                let pixel = img.get_pixel_mut(x, y);
                pixel[0] = clamp_color(pixel[0] as i32 + rng.random_range(-noise_level..=noise_level));
                pixel[1] = clamp_color(pixel[1] as i32 + rng.random_range(-noise_level..=noise_level));
                pixel[2] = clamp_color(pixel[2] as i32 + rng.random_range(-noise_level..=noise_level));
            }
        }
    }

    // 6. 计算文字指标
    let scaled_font = font.as_scaled(scale);
    let width: f64 = text1.chars().map(|c| scaled_font.h_advance(scaled_font.glyph_id(c)) as f64).sum();

    let text_metrics = TextMetrics {
        width,
        ascent: scaled_font.ascent() as f64,
        descent: scaled_font.descent().abs() as f64,
    };

    // 7. 计算中心 20x20 区域平均值
    let mut sums = [0u64; 4];

    for y in 40..60 {
        for x in 40..60 {
            let pixel = img.get_pixel(x, y);
            for i in 0..4 {
                sums[i] += pixel[i] as u64;
            }
        }
    }

    let image_stats = ImageStats {
        r_mean: (sums[0] / 400) as u8,
        g_mean: (sums[1] / 400) as u8,
        b_mean: (sums[2] / 400) as u8,
        a_mean: (sums[3] / 400) as u8,
        sample_count: 400,
    };

    // 8. PNG 编码
    let mut buffer = Cursor::new(Vec::new());
    img.write_to(&mut buffer, ImageFormat::Png).unwrap();

    // 保存 PNG 用于调试
    std::fs::write("canvas_debug.png", buffer.get_ref()).expect("保存 Canvas PNG 失败");    

    let data_url = format!("data:image/png;base64,{}", STANDARD.encode(buffer.into_inner()));

    // 9. 组装指纹
    let result = FingerprintResult {
        canvas_fingerprint: CanvasFingerprint {
            width: CANVAS_W,
            height: CANVAS_H,
            data_url,
            text_metrics,
            image_stats,
        },
    };

    let key = canvas_key_from_obj(&result);
    (result, key)
}

// 独立调试入口
fn main() {
    let (fp, key) = generate_random_canvas_dataurl(
        None,
        Some(r"C:\Windows\Fonts\arial.ttf"),
        2,
        0.8,
        true,
    );

    println!("{}", serde_json::to_string_pretty(&fp).unwrap());
    println!("Canvas Key: {}", key);
}
