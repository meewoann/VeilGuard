// One Tesseract, off the page's thread. Classic worker: the WASM core is a plain script. Gets a picture, answers {text, conf};
// the picture goes nowhere else. Several of these run side by side for long scans (ocr-pool.js).
const CORE = "https://cdn.jsdelivr.net/npm/tesseract.js-core@7.0.0/tesseract-core-simd-lstm";
const ready = (async () => {
  importScripts(`${CORE}.js`);
  const [ocr, core, model] = await Promise.all([
    import("./ocr.js"),
    TesseractCore({ locateFile: () => `${CORE}.wasm`, print: () => {}, printErr: () => {} }),  // never log anything about the page
    fetch("../assets/ocr/vie.traineddata").then((r) => { if (!r.ok) throw new Error(`vie.traineddata ${r.status}`); return r.arrayBuffer(); }),
  ]);
  return { ocr, tess: ocr.openTesseract(core, new Uint8Array(model)) };
})();
ready.catch(() => {});

/** An ImageBitmap on white. */
function pixels(bitmap) {
  const canvas = new OffscreenCanvas(bitmap.width, bitmap.height), c = canvas.getContext("2d", { willReadFrequently: true });
  c.fillStyle = "#fff";
  c.fillRect(0, 0, canvas.width, canvas.height);
  c.drawImage(bitmap, 0, 0);
  bitmap.close();
  return c.getImageData(0, 0, canvas.width, canvas.height);
}

onmessage = async ({ data: { id, picture } }) => {
  try {
    const { ocr, tess } = await ready, { data, width, height } = picture instanceof ImageData ? picture : pixels(picture);
    postMessage({ id, ...ocr.read(tess, ocr.grey(data, width, height)) });
  } catch (e) {
    postMessage({ id, error: e?.name || "Error" });
  }
};
