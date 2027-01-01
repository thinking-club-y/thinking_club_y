"""Pack only a chat-approved caption and ordered 4:5 slides. No API credentials needed to pack."""
import io, json, os, sys, zipfile
from datetime import date
from pathlib import Path
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.kdf.hkdf import HKDF
from cryptography.hazmat.primitives.asymmetric.x25519 import X25519PrivateKey, X25519PublicKey
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from PIL import Image, ImageOps

def derive(secret, purpose):
    return HKDF(algorithm=hashes.SHA256(), length=32, salt=None,
                info=b"thinking-note/weekly/v1/" + purpose).derive(secret)

def recipient():
    secret = os.environ["CLOUD_SECRET"].encode()
    if not secret:
        raise ValueError("Missing credential")
    return X25519PrivateKey.from_private_bytes(derive(secret, b"queue"))

def check(day, caption, slides):
    d = date.fromisoformat(day)
    if d.isoformat() != day or d.weekday() not in (2, 5):
        raise ValueError("Use a Wednesday or Saturday KST")
    if not caption.strip() or len(caption)>2200 or not 2 <= len(slides) <= 10:
        raise ValueError("Caption or slide count")
    for item in slides:
        if len(item)>8_000_000:
            raise ValueError("Too large")
        with Image.open(io.BytesIO(item)) as im:
            if im.size != (1080,1350) or im.format != "JPEG":
                raise ValueError("Expected 1080 x 1350 JPEG")
            im.load()

def jpeg(path):
    with Image.open(path) as src:
        im = ImageOps.exif_transpose(src).convert("RGBA")
        out = Image.new("RGB", im.size, "white")
        out.paste(im, mask=im.getchannel("A"))
        buf = io.BytesIO()
        out.save(buf, "JPEG", quality=96, subsampling=0, optimize=True)
        return buf.getvalue()

def pack(public, day, caption, slides):
    check(day, caption, slides)
    buf = io.BytesIO()
    with zipfile.ZipFile(buf,"w") as z:
        z.writestr("caption.txt",caption)
        for i,data in enumerate(slides):
            z.writestr(f"{i}.jpg",data)
    key = X25519PrivateKey.generate()
    shared = key.exchange(X25519PublicKey.from_public_bytes(public))
    nonce = os.urandom(12)
    return key.public_key().public_bytes_raw()+nonce+AESGCM(derive(shared,b"slides")).encrypt(nonce,buf.getvalue(),day.encode())

def unpack(day, data):
    shared = recipient().exchange(X25519PublicKey.from_public_bytes(data[:32]))
    plain = AESGCM(derive(shared,b"slides")).decrypt(data[32:44],data[44:],day.encode())
    with zipfile.ZipFile(io.BytesIO(plain)) as z:
        if not 3 <= len(z.filelist) <= 11 or any(f.compress_type or f.file_size>8_000_000 for f in z.filelist):
            raise ValueError("Bad package")
        caption=z.read("caption.txt").decode()
        slides=[z.read(f"{i}.jpg") for i in range(len(z.filelist)-1)]
    check(day,caption,slides)
    return caption,slides

if __name__=="__main__":
    _,pub,day,caption,*images=sys.argv
    target=Path("weekly/approved")/(day+".box")
    target.parent.mkdir(parents=True,exist_ok=True)
    data=pack(bytes.fromhex(Path(pub).read_text().strip()),day,Path(caption).read_text(),[jpeg(f) for f in images])
    with target.open("xb") as file:
        file.write(data)
