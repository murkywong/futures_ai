# rand_canvas.py
import io, os, base64, json, hashlib, random
from PIL import Image, ImageDraw, ImageFont
from pathlib import Path

CANVAS_W = 100
CANVAS_H = 100
HASH_LENGTH = 32


dataURL = "data:image/png;base64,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"

def pil_font(font_path: str = None, size: int = 14):
    try:
        if font_path:
            return ImageFont.truetype(font_path, size)
        return ImageFont.truetype("arial.ttf", size)
    except Exception:
        return ImageFont.load_default()

def js_style_json_str(obj):
    return json.dumps(obj, separators=(",", ":"), ensure_ascii=False)

def canvas_key_from_obj(obj, length=HASH_LENGTH):
    s = js_style_json_str(obj)
    return hashlib.sha256(s.encode("utf-8")).hexdigest()[:length]

def generate_random_canvas_dataurl(
    seed: int = None,
    font_path: str = None,
    noise_level: int = 2,          # 每像素最大扰动（0-255），建议小（1-3）
    jitter_px: float = 0.8,        # 文字微偏移最大像素
    vary_gradient: bool = True
):
    """
    生成每次不同的 canvas dataURL（可控随机）。
    返回 (fp_dict, canvas_key)
    fp_dict 包含: width,height,dataURL,textMetrics,imageStats
    """
    if seed is not None:
        rnd = random.Random(seed)
    else:
        rnd = random.Random()

    # create base image
    img = Image.new("RGBA", (CANVAS_W, CANVAS_H), (255,255,255,0))
    draw = ImageDraw.Draw(img)

    # draw same rectangle but with possible tiny color jitter
    base_rect_color = (255, 102, 0)  # #f60
    rect_color = tuple(max(0, min(255, c + rnd.randint(-5, 5))) for c in base_rect_color)
    draw.rectangle([25, 1, 25+32, 1+20], fill=rect_color + (255,))

    # load font
    font = pil_font(font_path=font_path, size=14)

    # micro jitter for text positions
    j1x = rnd.uniform(-jitter_px, jitter_px)
    j1y = rnd.uniform(-jitter_px, jitter_px)
    j2x = rnd.uniform(-jitter_px, jitter_px)
    j2y = rnd.uniform(-jitter_px, jitter_px)

    # text1
    text1 = "Browser"
    color1 = (0, 102, 153)  # #069
    # allow slight alpha randomness (0.9-1.0)
    a1 = int(255 * rnd.uniform(0.95, 1.0))
    draw.text((2 + j1x, 15 + j1y), text1, font=font, fill=color1 + (a1,))

    # text2 with alpha ~0.7
    text2 = "Fingerprint"
    color2 = (102, 204, 0)
    a2 = int(255 * rnd.uniform(0.65, 0.75))
    draw.text((4 + j2x, 17 + j2y), text2, font=font, fill=color2 + (a2,))

    # filled circle with alpha 0.5 and slight radius jitter
    r = 25 + rnd.uniform(-0.7, 0.7)
    circle_bbox = [50 - r, 50 - r, 50 + r, 50 + r]
    overlay = Image.new("RGBA", (CANVAS_W, CANVAS_H), (0,0,0,0))
    odraw = ImageDraw.Draw(overlay)
    alpha_circle = int(255 * rnd.uniform(0.45, 0.55))
    odraw.ellipse(circle_bbox, fill=(255,0,0, alpha_circle))
    img = Image.alpha_composite(img, overlay)
    draw = ImageDraw.Draw(img)

    # gradient rect: optionally vary colors slightly
    grad = Image.new("RGBA", (CANVAS_W, 10))
    gdraw = ImageDraw.Draw(grad)
    if vary_gradient:
        # jitter left/right color a bit
        left_r = int(255 * rnd.uniform(0.95, 1.0))
        right_b = int(255 * rnd.uniform(0.95, 1.0))
    else:
        left_r = 255; right_b = 255
    for i in range(CANVAS_W):
        rcol = int(left_r * (1 - i/(CANVAS_W-1)))
        bcol = int(right_b * (i/(CANVAS_W-1)))
        gdraw.line([(i,0),(i,9)], fill=(rcol,0,bcol,255))
    img.paste(grad, (0,80), grad)

    # Add tiny random noise in peripheral area to avoid changing central stats too much
    px = img.load()
    # 保存 PNG 用于调试
    img.save("canvas_debug.png", format="PNG")
    # choose a ring area — pixels with distance from center > 12 (so center 20x20 preserved mostly)
    cx, cy = CANVAS_W//2, CANVAS_H//2
    for y in range(CANVAS_H):
        for x in range(CANVAS_W):
            dx = x - cx; dy = y - cy
            if dx*dx + dy*dy > 12*12 and rnd.random() < 0.02:  # 2% chance per pixel in ring
                r0,g0,b0,a0 = px[x,y]
                # small noise only in alpha or low color change
                nr = max(0, min(255, r0 + rnd.randint(-noise_level, noise_level)))
                ng = max(0, min(255, g0 + rnd.randint(-noise_level, noise_level)))
                nb = max(0, min(255, b0 + rnd.randint(-noise_level, noise_level)))
                na = a0  # keep alpha for most pixels (avoid heavy alpha change)
                px[x,y] = (nr, ng, nb, na)

    # compute textMetrics approximation (Pillow metrics)
    try:
        if hasattr(font, "getbbox"):
            bbox = font.getbbox(text1)
            tm_width = float(bbox[2] - bbox[0])
            tm_ascent = float(-bbox[1]) if bbox[1] is not None else 0.0
            tm_descent = float(bbox[3] - bbox[1]) if bbox[3] is not None else 0.0
            textMetrics = {
                "width": tm_width,
                "actualBoundingBoxAscent": tm_ascent,
                "actualBoundingBoxDescent": tm_descent
            }
        else:
            size = font.getsize(text1)
            textMetrics = {"width": float(size[0])}
    except Exception:
        textMetrics = {"width": 0.0}

    # imageStats sample center 20x20
    left = max(0, cx-10); top = max(0, cy-10)
    sample = img.crop((left, top, left+20, top+20)).convert("RGBA")
    pixels = list(sample.get_flattened_data())
    r_sum = g_sum = b_sum = a_sum = 0
    for (r,g,b,a) in pixels:
        r_sum += r; g_sum += g; b_sum += b; a_sum += a
    count = len(pixels)
    imageStats = {
        "r_mean": round(r_sum / count),
        "g_mean": round(g_sum / count),
        "b_mean": round(b_sum / count),
        "a_mean": round(a_sum / count),
        "sampleCount": count
    }

    # produce dataURL
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    png_bytes = buf.getvalue()
    b64 = base64.b64encode(png_bytes).decode("ascii")
    dataURL = "data:image/png;base64," + b64

    fp = {
        "width": CANVAS_W,
        "height": CANVAS_H,
        "dataURL": dataURL,
        "textMetrics": textMetrics,
        "imageStats": imageStats
    }

    canvas_key = canvas_key_from_obj(fp)
    return {"canvasFingerprint": fp}, canvas_key


# quick demo
if __name__ == "__main__":
    fp, key = generate_random_canvas_dataurl(seed=random.randint(0, 10000000))
    print(fp)
    print(key)
    OUTFILE = Path("fingerprints_test.json")
    with OUTFILE.open("w", encoding="utf-8") as f:
        json.dump({"canvasFingerprint": fp}, f, ensure_ascii=False, indent=2)
    # for i in range(3):
    #     fp, key = generate_random_canvas_dataurl(seed=i)
    #     print(f"[{i}] canvasKey={key}, dataURL head={fp}...")
