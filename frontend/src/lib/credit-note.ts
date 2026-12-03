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
  const blanks = Math.max(0, (settings.paper === 'full' ? 22 : 4) - transaction.details.length);
  const discount = transaction.discount_total ?? 0;
  const downPayment = transaction.down_payment_amount ?? 0;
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
    body { width:${width}; min-height:${height}; margin:0; padding:6mm 12mm; color:#000; background:white; font:400 10pt/1.2 Arial,Helvetica,sans-serif; -webkit-print-color-adjust:exact; print-color-adjust:exact; }
    .heading { border:0; padding:0 0 2mm; break-inside:avoid; }
    h1 { margin:0 0 1.5mm; text-align:center; font-size:12pt; font-weight:bold; }
    .header-grid { display:grid; grid-template-columns:1fr 1fr; gap:8mm; align-items:end; }
    .meta { text-align:left; }
    .meta p, .store p { margin:0 0 .7mm; overflow-wrap:anywhere; }
    .meta .secondary { font-size:10pt; }
    .store { text-align:center; }
    .store-name { font-size:11pt; font-weight:700; }
    table { width:100%; border-collapse:collapse; table-layout:fixed; } th { font-weight:700; font-size:10pt; border-top:4px double; border-bottom:4px double; }
    th,td { border-left:1.4px solid; border-right:1.4px solid; padding:1.2mm; overflow-wrap:anywhere; } td { border-bottom:1.4px solid; vertical-align:top; }
    th:first-child,td:first-child { border-left:0; } th:last-child,td:last-child { border-right:0; }
    tr { break-inside:avoid; } thead { display:table-header-group; } small { display:block; font-size:10pt; margin-top:.8mm; }
    .center { text-align:center; } .number { text-align:right; font-variant-numeric:tabular-nums; } .blank td { height:6mm; }
    .bottom { break-inside:avoid; padding-top:2mm; } .summary { display:flex; justify-content:space-between; gap:8mm; align-items:start; }
    .totals { min-width:75mm; } .totals div { display:flex; justify-content:space-between; gap:4mm; margin-bottom:1mm; } .totals dt,.totals dd { margin:0; }
    .signatures { display:grid; grid-template-columns:1fr 1fr; gap:30mm; text-align:center; margin-top:3mm; align-items:start; }
    .signature { padding-top:10mm; }
    .with-down-payment { padding-block:4mm; }
    .with-down-payment th,.with-down-payment td { padding:1mm; }
    .with-down-payment .totals { margin:0; }
    .with-down-payment .signatures { margin-top:2mm; }
    .with-down-payment .signature { padding-top:6mm; }
    .notice { font-size:10pt; max-width:110mm; margin:0; } .void { border:2px solid; padding:1mm; text-align:center; margin-bottom:2mm; font-weight:bold; }
    ${NOTE_PRINT_STYLES}
    @media print { html { height:auto; } body { width:${width}; max-width:100%; height:auto; min-height:0; padding:6mm 12mm; overflow:visible; } }
  </style></head><body${downPayment > 0 ? ' class="with-down-payment"' : ''}>
  <header class="heading">
    <h1>Nota Penjualan Tempo</h1>
    ${transaction.status === 'returned' ? '<p class="void">TRANSAKSI DIRETUR. NOTA DIBATALKAN</p>' : ''}
    <div class="header-grid"><div class="meta">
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
