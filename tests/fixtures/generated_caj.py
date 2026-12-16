"""Generate a synthetic canonical CAJ (offset table and raw page objects)."""
from pathlib import Path
from struct import pack_into

def make_caj(path: Path) -> None:
    buffer = bytearray(0x200)
    buffer[:4] = b"CAJ\0"
    pack_into("<II", buffer, 0x10, 2, 0x180)  # page count and offset-to-pointer
    pack_into("<I", buffer, 0x180, len(buffer))
    pack_into("<I", buffer, 0x110, 0)
    out = bytearray(b"\r")
    def obj(number: int, body: bytes):
        out.extend(f"{number} 0 obj\r".encode())
        out.extend(body + b"\rendobj\r")
    obj(2, b"<< /Type /Pages /Kids [3 0 R 4 0 R] /Count 2 >>")
    for n,c in ((3,6),(4,7)):
        obj(n,f"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Resources << /Font << /F1 5 0 R >> >> /Contents {c} 0 R >>".encode())
    obj(5,b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>")
    for n,token in ((6,"Synthetic CAJ first page: amber river"),(7,"Synthetic CAJ second page: cedar bridge")):
        stm=f"BT /F1 16 Tf 72 700 Td ({token}) Tj ET".encode() + b" " * 7800
        obj(n,f"<< /Length {len(stm)} >>\rstream\n".encode()+stm+b"\nendstream")
    path.write_bytes(buffer+out)
if __name__ == "__main__":
    make_caj(Path(__file__).with_name("synthetic-two-pages.caj"))
