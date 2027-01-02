/** Reads a barcode from a photo in the browser. The photo never leaves the device. */
import type * as ZXing from "@zxing/library";

/** Whether 8, 12, 13 or 14 digits end in the right check digit. */
export function isBarcode(code: string): boolean {
  if (!/^(\d{8}|\d{12,14})$/.test(code)) return false;
  const digits = [...code].map(Number);
  const check = digits.pop();
  const sum = digits.reverse().reduce((total, d, i) => total + d * (i % 2 ? 1 : 3), 0);
  return (10 - (sum % 10)) % 10 === check;
}

export const aboutBarcode = (code: string) => `What are the nutrition facts for the packaged product with barcode ${code}?`;

/** The photo in greys, its long side `edge` pixels at most. */
function greys(photo: ImageBitmap, edge: number) {
  const k = Math.min(1, edge / Math.max(photo.width, photo.height));
  const w = Math.max(1, Math.round(photo.width * k)), h = Math.max(1, Math.round(photo.height * k));
  const canvas = document.createElement("canvas");
  [canvas.width, canvas.height] = [w, h];
  const pen = canvas.getContext("2d")!;
  pen.drawImage(photo, 0, 0, w, h);
  const { data } = pen.getImageData(0, 0, w, h);
  return { w, h, grey: Uint8ClampedArray.from({ length: w * h }, (_, i) => (data[i * 4]! * 299 + data[i * 4 + 1]! * 587 + data[i * 4 + 2]! * 114) / 1000) };
}

function turned({ w, h, grey }: ReturnType<typeof greys>) {
  const out = new Uint8ClampedArray(grey.length);
  for (let y = 0; y < h; y++) for (let x = 0; x < w; x++) out[x * h + (h - 1 - y)] = grey[y * w + x]!;
  return { w: h, h: w, grey: out };
}

function read(zx: typeof ZXing, picture: ReturnType<typeof greys>): string | null {
  const { EAN_13, EAN_8, UPC_A, UPC_E } = zx.BarcodeFormat;
  const reader = new zx.MultiFormatReader();
  reader.setHints(new Map<ZXing.DecodeHintType, unknown>([[zx.DecodeHintType.POSSIBLE_FORMATS, [EAN_13, EAN_8, UPC_A, UPC_E]], [zx.DecodeHintType.TRY_HARDER, true]]));
  for (let turn = 0; turn < 4; turn++) {
    try {
      const code = reader.decodeWithState(new zx.BinaryBitmap(new zx.HybridBinarizer(new zx.RGBLuminanceSource(picture.grey, picture.w, picture.h)))).getText();
      if (isBarcode(code)) return code;
    } catch { /* none at this angle */ }
    picture = turned(picture);
  }
  return null;
}

/** The reader is loaded only when somebody scans. */
export async function barcodeOf(photo: ImageBitmap): Promise<string | null> {
  const zx = await import("@zxing/library");
  return read(zx, greys(photo, 1600)) ?? read(zx, greys(photo, 1000));
}

export const opened = (file: File) => createImageBitmap(file, { imageOrientation: "from-image" }).catch(() => null);

/** The first barcode in the photos, or null. */
export async function barcodeIn(photos: File[]): Promise<string | null> {
  for (const file of photos) {
    const photo = await opened(file);
    const code = photo && await barcodeOf(photo);
    photo?.close();
    if (code) return code;
  }
  return null;
}
