// OCR workers for one document. Started with the first page that needs them, ended with the document: Tesseract's memory is freed.
export function ocrPool(signal) {
  const size = Math.min(4, Math.max(1, (navigator.hardwareConcurrency || 2) >> 1)), workers = [], waiting = new Map();
  let seq = 0, closed = false;
  const fail = (e) => { for (const w of waiting.values()) w.reject(e); waiting.clear(); };
  const start = () => {
    const w = new Worker(new URL("ocr-worker.js", import.meta.url));
    w.load = 0;
    w.onmessage = ({ data }) => {
      const p = waiting.get(data.id);
      waiting.delete(data.id);
      w.load--;
      if (data.error) p?.reject(new Error(`OCR: ${data.error}`)); else p?.resolve(data);
    };
    w.onerror = (e) => fail(new Error(`OCR: ${e.message || "worker crashed"}`));
    workers.push(w);
    return w;
  };
  const close = () => { closed = true; workers.splice(0).forEach((w) => w.terminate()); fail(new DOMException("aborted", "AbortError")); signal?.removeEventListener("abort", close); };
  if (signal?.aborted) close(); else signal?.addEventListener("abort", close);
  return {
    size,
    /** ImageData or ImageBitmap (handed over) -> promise of {text, conf}. */
    read(picture) {
      if (closed) return Promise.reject(new DOMException("aborted", "AbortError"));
      const idle = workers.find((w) => !w.load);
      const w = idle ?? (workers.length < size ? start() : workers.reduce((a, b) => b.load < a.load ? b : a));
      w.load++;
      return new Promise((resolve, reject) => { waiting.set(++seq, { resolve, reject }); w.postMessage({ id: seq, picture }, [picture.data?.buffer ?? picture]); });
    },
    close,
  };
}
