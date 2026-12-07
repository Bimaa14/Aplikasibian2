import type { Transaction } from './types';
import type { NoteSettings } from './sales-note';
import { NOTE_PRINT_STYLES } from './note-print';
import { formatPaymentMethodDetail } from './payments';

const esc = (value: unknown) => String(value ?? '').replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' })[c]!);
const money = (value: number) => new Intl.NumberFormat('id-ID', { style: 'currency', currency: 'IDR', minimumFractionDigits: 2 }).format(value).replace(/\s/g, '');

/** Credit form matching the Cash note header scale; keeps credit-specific table and totals. */
export function buildCreditNote(transaction: Transaction, settings: NoteSettings) {
  const width = '241.3mm';
  const height = settings.paper === 'full' ? '279.4mm' : '139.7mm';
  const rows = transaction.details.map(line => `<tr><td class="center">${esc(line.qty)}</td><td>${esc(line.product_size || line.product_name)}${line.product_size ? `<small>${esc(line.product_name)}</small>` : ''}</td><td>${esc(line.product_brand || '-')}</td><td class="number">${money(line.price)}</td><td class="number">${money(line.subtotal)}</td></tr>`).join('');
  const downPayment = transaction.down_payment_amount ?? 0;
  const blanks = Math.max(0, (settings.paper === 'full' ? 20 : (downPayment > 0 ? 1 : 2)) - transaction.details.length);
  const discount = transaction.discount_total ?? 0;
  const remaining = Math.max(0, Math.round((transaction.total_amount - downPayment) * 100) / 100);
  const dpDetail = transaction.down_payment_method
    ? formatPaymentMethodDetail({
        method: transaction.down_payment_method,
        cash_amount: transaction.cash_amount,
        transfer_amount: transaction.transfer_amount,
        transfer_method: transaction.transfer_method,
        formatMoney: money,
      })
    : '';
  return `<!doctype html><html lang="id"><head><meta charset="utf-8"><title>Nota Tempo ${esc(transaction.invoice_number)}</title><style>
    @page { size: ${width} ${height}; margin: 0; }
    * { box-sizing: border-box; } html { color-scheme: light; background: white; }
    body { width:${width}; min-height:${height}; margin:0; padding:4mm 8mm; color:#000; background:white; font:700 11.5pt/1.18 Cambria,Georgia,"Times New Roman",Times,serif; -webkit-print-color-adjust:exact; print-color-adjust:exact; }
    .heading { border:0; padding:0 0 1.5mm; break-inside:avoid; }
    h1 { margin:0 0 1mm; text-align:center; font-size:15.5pt; font-weight:700; }
    .header-grid { display:grid; grid-template-columns:1fr 1fr; gap:5mm; align-items:end; }
    .meta { text-align:left; font-size:11pt; font-weight:700; }
    .meta p, .store p { margin:0 0 .5mm; overflow-wrap:anywhere; }
    .meta .secondary { font-size:10.5pt; font-weight:700; }
    .store { text-align:center; font-size:11pt; font-weight:700; }
    .store-name { font-size:13.5pt; font-weight:700; }
    table { width:100%; border-collapse:collapse; table-layout:fixed; }
    thead th { font-weight:700; font-size:11pt; border:1.8pt solid #000; padding:1.1mm 1mm; text-align:center; }
    tbody td { border-left:1.5pt dashed #000; border-right:0; border-bottom:0; padding:.85mm 1.2mm; font-size:11.5pt; font-weight:700; vertical-align:top; overflow-wrap:anywhere; }
    tbody td:first-child { border-left:1.8pt solid #000; }
    tbody td:last-child { border-right:1.8pt solid #000; }
    tbody tr:last-child td { border-bottom:1.8pt solid #000; }
    tr { break-inside:avoid; } thead { display:table-header-group; } small { display:block; font-size:10pt; font-weight:700; margin-top:.4mm; }
    .center { text-align:center; } .number { text-align:right; font-variant-numeric:lining-nums tabular-nums; font-size:11.5pt; font-weight:700; } .blank td { height:4.8mm; padding:0; }
    .bottom { break-inside:avoid; padding-top:1.4mm; } .summary { display:flex; justify-content:space-between; gap:5mm; align-items:start; }
    .totals { min-width:84mm; font-size:11pt; font-weight:700; font-variant-numeric:lining-nums tabular-nums; margin:0; } .totals div { display:flex; justify-content:space-between; gap:4mm; margin-bottom:.6mm; } .totals dt,.totals dd { margin:0; }
    .signatures { display:grid; grid-template-columns:1fr 1fr; gap:30mm; text-align:center; margin-top:2mm; align-items:start; font-size:11pt; font-weight:700; }
    .signature { padding-top:7mm; }
    .with-down-payment { padding-block:3mm; }
    .with-down-payment thead th,.with-down-payment tbody td { padding:.75mm 1mm; }
    .with-down-payment .totals { margin:0; }
    .with-down-payment .signatures { margin-top:1.2mm; }
    .with-down-payment .signature { padding-top:4.8mm; }
    .notice { font-size:10pt; font-weight:700; max-width:112mm; margin:0; } .void { border:1.8pt solid #000; padding:1mm; text-align:center; margin-bottom:1.5mm; font-weight:700; }
    ${NOTE_PRINT_STYLES}
    @media print { html { height:auto; } body { width:${width}; max-width:100%; height:auto; min-height:0; padding:4mm 8mm; overflow:visible; } }
  </style></head><body${downPayment > 0 ? ' class="with-down-payment"' : ''}>
  <header class="heading">
    <h1>Nota Penjualan Tempo</h1>
    ${transaction.status === 'returned' ? '<p class="void">TRANSAKSI DIRETUR. NOTA DIBATALKAN</p>' : ''}
    <div class="header-grid"><div class="meta recipient">
      <p><b>Nomor Transaksi : ${esc(transaction.invoice_number)}</b></p>
      <p>Majalaya, ${esc(transaction.date_key.split('-').reverse().join('/'))}</p>
      <p class="secondary">Kepada Yth. ${esc(transaction.customer_name || '-')}${transaction.vehicle_plate ? ` · Nopol : ${esc(transaction.vehicle_plate)}` : ''}</p>
      ${transaction.customer_address ? `<p class="secondary">${esc(transaction.customer_address)}</p>` : ''}
      <p class="secondary">Jatuh tempo : ${esc(transaction.due_date?.split('-').reverse().join('/') || '-')}${transaction.credit_term_days ? ` (${esc(transaction.credit_term_days)} hari)` : ''}</p>
    </div><div class="store"><p class="store-name">${esc(settings.name)}</p>
      ${settings.address ? `<p>${esc(settings.address)}</p>` : ''}
      ${settings.phone ? `<p>${esc(settings.phone)}</p>` : ''}
    </div></div>
  </header>
  <table aria-label="Rincian nota tempo"><colgroup><col style="width:12%"><col style="width:32%"><col style="width:18%"><col style="width:18%"><col style="width:20%"></colgroup><thead><tr><th>BANYAKNYA</th><th>UKURAN</th><th>MERK</th><th>SATUAN</th><th>TOTAL</th></tr></thead><tbody>${rows}${'<tr class="blank"><td></td><td></td><td></td><td></td><td></td></tr>'.repeat(blanks)}</tbody></table>
  <section class="bottom"><div class="summary"><p class="notice">Harga satuan sudah termasuk tambahan tempo. ${discount > 0 ? 'Total sudah setelah potongan item dan nota. ' : ''}${downPayment > 0 ? 'Nota mencatat tagihan dan uang muka awal. Pembayaran berikutnya dicatat pada kwitansi terpisah.' : 'Nota ini mencatat tagihan awal. Pembayaran dicatat pada kwitansi terpisah.'}</p><dl class="totals">${discount > 0 ? `<div><dt>Potongan nota</dt><dd>${money(discount)}</dd></div>` : ''}<div><dt><b>Total tagihan</b></dt><dd><b>${money(transaction.total_amount)}</b></dd></div>${downPayment > 0 ? `<div><dt>Uang muka</dt><dd>${money(downPayment)}</dd></div>${dpDetail ? `<div><dt>Pembayaran DP</dt><dd>${esc(dpDetail)}</dd></div>` : ''}<div><dt><b>Sisa piutang awal</b></dt><dd><b>${money(remaining)}</b></dd></div>` : ''}</dl></div>
  <div class="signatures"><div>Tanda Terima,<div class="signature">( ................................ )</div></div><div>Hormat Kami,<div class="signature">( ................................ )</div></div></div></section>
  </body></html>`;
}
