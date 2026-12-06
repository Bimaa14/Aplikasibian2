export const NOTE_PRINT_STYLES = `
  * { text-shadow: none; -webkit-text-stroke-width: 0; color: #000; }
  body { font-synthesis: none; text-rendering: geometricPrecision; }
  .bank-account { margin: 1.2mm 0 0; font-size: 10.5pt; font-weight: 700; line-height: 1.2; break-inside: avoid; text-align: left; }
  .bank-account p { margin: 0; }
  .bank-account .account-holder { margin-top: .4mm; }
`;

export const NOTE_BANK_ACCOUNT = `<section class="bank-account" aria-label="Rekening pembayaran">
  <p>Bank BCA</p>
  <p>3761155405</p>
  <p class="account-holder">A.N Warti Wulandari</p>
</section>`;
