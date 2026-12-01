"use strict";
// Dialogs shared by chat.html and anonymize.html (static markup, no user data). Loaded before app.js.
document.body.insertAdjacentHTML("beforeend", `
<dialog id="reviewDlg" class="review" aria-labelledby="reviewTitle">
  <header class="review-head">
    <div>
      <h2 id="reviewTitle">Kiểm tra dữ liệu nhạy cảm</h2>
      <span id="scanMode" class="mode-pill" aria-live="polite"></span>
      <p id="reviewSub" class="muted"></p>
    </div>
    <div id="deepBar" class="deep-bar" hidden></div>
  </header>
  <div id="reviewWarn" class="banner warn scan-warn" hidden></div>
  <div id="warnBox" class="banner warn" hidden></div>
  <div class="review-tools">
    <div id="layerFilters" class="filters" role="group" aria-label="Bật/tắt từng lớp phát hiện"></div>
    <div id="labelChips" class="chips"></div>
  </div>
  <div class="review-body">
    <section>
      <h3>Bản gốc <span class="muted">(chỉ hiện trên máy bạn · bấm để bỏ che · bôi đen để che thêm)</span></h3>
      <div id="origView" class="doc" translate="no"></div>
    </section>
    <section>
      <h3 id="previewTitle">Bản AI sẽ nhận</h3>
      <div id="simBanner" class="banner danger" hidden></div>
      <div id="previewView" class="doc preview" translate="no"></div>
    </section>
  </div>
  <footer class="review-foot">
    <span id="reviewHint" class="muted"></span>
    <button id="cancelReview" class="ghost-btn" type="button">Hủy</button>
    <button id="confirmReview" class="primary-btn" type="button">Gửi bản đã ẩn danh</button>
  </footer>
  <div id="addPopover" class="popover" hidden>
    <label>Che đoạn đã chọn dưới nhãn
      <select id="addLabel"></select>
    </label>
    <button id="addBtn" class="primary-btn" type="button">Ẩn thêm</button>
  </div>
</dialog>

<dialog id="blockedDlg" class="blocked" aria-labelledby="blockedTitle">
  <h2 id="blockedTitle"><svg class="ic" aria-hidden="true"><use href="#ban"/></svg> VeilGuard đã chặn file này</h2>
  <p id="blockedReason"></p>
  <p class="muted">File không được gửi tới AI.</p>
  <form method="dialog"><button class="primary-btn">Đóng</button></form>
</dialog>

<dialog id="codeDlg" class="blocked guide" aria-labelledby="codeTitle">
  <h2 id="codeTitle">Mã truy cập demo</h2>
  <p>Chat dùng AI thật nên cần mã do người tổ chức cung cấp. Chỉ bản đã ẩn danh được gửi đi.</p>
  <p id="codeError" class="err" role="alert" hidden>Mã không đúng, hãy nhập lại.</p>
  <form method="dialog">
    <input id="codeInput" class="code-input" type="password" autocomplete="off" aria-label="Mã truy cập demo" required autofocus>
    <button class="primary-btn" value="ok" id="codeOk">Tiếp tục</button>
    <button class="ghost-btn" value="cancel" formnovalidate>Để sau</button>
  </form>
</dialog>

<dialog id="gpuDlg" class="blocked guide" aria-labelledby="gpuTitle">
  <h2 id="gpuTitle"><svg class="ic" aria-hidden="true"><use href="#zap"/></svg> Bật GPU để AI quét sâu</h2>
  <p id="gpuWhy"></p>
  <ol id="gpuSteps"></ol>
  <details id="gpuMore"></details>
  <p id="gpuAfter" class="muted"></p>
  <p class="muted">Chưa bật vẫn dùng được quét nhanh (NER + rules), nhưng không bắt được thông tin cần hiểu ngữ cảnh như sức khỏe, thu nhập.</p>
  <form method="dialog">
    <label><input type="checkbox" id="gpuHide"> Không tự hiện lại</label>
    <button class="primary-btn">Để sau</button>
  </form>
</dialog>
`);

// Icon sprite, inlined once so every <use href="#name"> resolves without another request.
fetch("icons/lucide.svg").then((r) => r.text()).then((svg) => document.body.insertAdjacentHTML("afterbegin", `<div hidden>${svg}</div>`));
