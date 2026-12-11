"""Synthetic, sanitized test screenshots (fictional names/numbers; public institutional address only)."""
import os, random
from PIL import Image, ImageDraw, ImageFilter, ImageFont
OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "inputs")
def font(sz):
    for f in ("/System/Library/Fonts/Supplemental/Arial.ttf", "/Library/Fonts/Arial.ttf", "/System/Library/Fonts/Helvetica.ttc"):
        if os.path.exists(f): return ImageFont.truetype(f, sz)
    return ImageFont.load_default()
def card(lines, w=900, title=None, bg="white"):
    h = 120 + 56 * len(lines); im = Image.new("RGB", (w, h), bg); d = ImageDraw.Draw(im)
    y = 30
    if title: d.text((40, y), title, fill="black", font=font(40)); y += 70
    for ln in lines: d.text((40, y), ln, fill=(20, 20, 20), font=font(30)); y += 56
    return im
ad = ["2BR apartment, Back Bay - Boston, MA 02116", "Address: 700 Boylston St, Boston, MA 02116",
      "Rent: $1,150 / month, utilities included", "Bedrooms: 2   Type: entire unit, 12-month lease",
      "Contact: Daniel (owner) - text only", "Deposit required before showing."]
card(ad, title="FOR RENT").save(f"{OUT}/ad.png")
chat = ["Landlord: Hi! I'm overseas for work so I can't show the place.", "Me: Can someone else show it to me?",
        "Landlord: No, but send the $1,150 deposit by Zelle today and I'll mail the keys.",
        "Landlord: Other students are interested, so you need to decide in 2 hours.",
        "Me: I'd like to see it first."]
im = card(chat, w=1100, title="Messages"); im.save(f"{OUT}/chat.png")
low = card(ad, title="FOR RENT").resize((300, 110)).filter(ImageFilter.GaussianBlur(1.2)).resize((900, 330))
low.convert("L").save(f"{OUT}/ad_lowquality.jpg", quality=25)
card(["Cozy room near campus!!", "DM for details"], title="Sublet").save(f"{OUT}/ad_incomplete.png")
open(f"{OUT}/not_an_image.png", "wb").write(b"%PDF-1.4 this is not an image\n" * 50)
random.seed(1)
big = Image.frombytes("RGB", (2600, 2600), bytes(random.getrandbits(8) for _ in range(2600 * 2600 * 3)))
big.save(f"{OUT}/oversized.png")  # incompressible noise > 5 MB
for f in sorted(os.listdir(OUT)): print(f, os.path.getsize(f"{OUT}/{f}"))
