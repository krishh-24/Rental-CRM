"""
Export engine for Financial Reports to Microsoft Excel (.xlsx) and Adobe PDF (.pdf).

Features:
- Professional styling with brand colors and clean layout.
- Proper Decimal / monetary formatting with thousand separators.
- Automatic column width adjustments in Excel.
- Clean printable PDF layouts with headers, footers, and page numbers.
"""
import datetime
import io
from decimal import Decimal

import openpyxl
from django.http import HttpResponse
from django.utils import timezone
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4, landscape
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.platypus import (
    Paragraph,
    SimpleDocTemplate,
    Spacer,
    Table,
    TableStyle,
)


def _format_currency(val):
    if val is None:
        return '₹0.00'
    try:
        dec = Decimal(str(val))
        return f"₹{dec:,.2f}"
    except Exception:
        return str(val)


# =========================================================================
# EXCEL EXPORT
# =========================================================================
def export_report_to_excel(report_type, report_data):
    """
    Generate a polished, professionally formatted Excel workbook for any financial report.
    """
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = report_data.get('title', 'Financial Report')[:31]
    ws.views.sheetView[0].showGridLines = True

    # Palette
    brand_blue = '1E3A8A'
    header_blue = '2563EB'
    total_gray = 'E2E8F0'
    alt_row = 'F8FAFC'

    font_title = Font(name='Calibri', size=15, bold=True, color='FFFFFF')
    font_subtitle = Font(name='Calibri', size=11, bold=True, color='FFFFFF')
    font_meta = Font(name='Calibri', size=9, italic=True, color='475569')
    font_th = Font(name='Calibri', size=10, bold=True, color='FFFFFF')
    font_td = Font(name='Calibri', size=10)
    font_total = Font(name='Calibri', size=10, bold=True, color='0F172A')

    fill_title = PatternFill(start_color=brand_blue, end_color=brand_blue, fill_type='solid')
    fill_sub = PatternFill(start_color=header_blue, end_color=header_blue, fill_type='solid')
    fill_th = PatternFill(start_color='334155', end_color='334155', fill_type='solid')
    fill_total = PatternFill(start_color=total_gray, end_color=total_gray, fill_type='solid')
    fill_alt = PatternFill(start_color=alt_row, end_color=alt_row, fill_type='solid')

    thin_border = Border(
        left=Side(style='thin', color='CBD5E1'),
        right=Side(style='thin', color='CBD5E1'),
        top=Side(style='thin', color='CBD5E1'),
        bottom=Side(style='thin', color='CBD5E1')
    )
    total_border = Border(
        top=Side(style='thin', color='64748B'),
        bottom=Side(style='double', color='0F172A')
    )

    # 1. Header Rows
    headers, rows, totals = _get_report_table_data(report_type, report_data)
    num_cols = max(len(headers), 4)

    # Row 1: App Title Banner
    ws.merge_cells(start_row=1, start_column=1, end_row=1, end_column=num_cols)
    cell_r1 = ws.cell(row=1, column=1, value='RENTAL MANAGEMENT CRM — FINANCIAL SYSTEM')
    cell_r1.font = font_title
    cell_r1.fill = fill_title
    cell_r1.alignment = Alignment(horizontal='center', vertical='center')
    ws.row_dimensions[1].height = 28

    # Row 2: Report Title
    ws.merge_cells(start_row=2, start_column=1, end_row=2, end_column=num_cols)
    cell_r2 = ws.cell(row=2, column=1, value=report_data.get('title', 'Financial Report').upper())
    cell_r2.font = font_subtitle
    cell_r2.fill = fill_sub
    cell_r2.alignment = Alignment(horizontal='center', vertical='center')
    ws.row_dimensions[2].height = 22

    # Row 3: Metadata
    generated_at = timezone.localtime().strftime('%d %b %Y, %I:%M %p')
    filter_str = f"Generated: {generated_at}"
    if report_data.get('date_from') or report_data.get('date_to'):
        df = report_data.get('date_from') or 'Start'
        dt = report_data.get('date_to') or 'Present'
        filter_str += f" | Date Range: {df} to {dt}"
    if report_data.get('shop'):
        filter_str += f" | Shop: {report_data['shop'].name_or_number}"

    ws.merge_cells(start_row=3, start_column=1, end_row=3, end_column=num_cols)
    cell_r3 = ws.cell(row=3, column=1, value=filter_str)
    cell_r3.font = font_meta
    cell_r3.alignment = Alignment(horizontal='left', vertical='center')
    ws.row_dimensions[3].height = 18

    # Empty spacer row 4
    ws.row_dimensions[4].height = 10

    # Row 5: Column Headers
    header_row_idx = 5
    for col_idx, th in enumerate(headers, 1):
        c = ws.cell(row=header_row_idx, column=col_idx, value=th)
        c.font = font_th
        c.fill = fill_th
        c.alignment = Alignment(horizontal='center', vertical='center', wrap_text=True)
        c.border = thin_border
    ws.row_dimensions[header_row_idx].height = 24

    # Data Rows
    current_row = 6
    for idx, row in enumerate(rows):
        is_even = (idx % 2 == 0)
        for col_idx, val in enumerate(row, 1):
            c = ws.cell(row=current_row, column=col_idx)
            if isinstance(val, (int, float, Decimal)):
                c.value = float(val)
                c.number_format = '#,##0.00'
                c.alignment = Alignment(horizontal='right', vertical='center')
            elif isinstance(val, datetime.date):
                c.value = val.strftime('%Y-%m-%d')
                c.alignment = Alignment(horizontal='center', vertical='center')
            else:
                c.value = str(val) if val is not None else ''
                c.alignment = Alignment(horizontal='left', vertical='center')

            c.font = font_td
            c.border = thin_border
            if is_even:
                c.fill = fill_alt

        ws.row_dimensions[current_row].height = 20
        current_row += 1

    # Totals Row
    if totals:
        for col_idx, val in enumerate(totals, 1):
            c = ws.cell(row=current_row, column=col_idx)
            if isinstance(val, (int, float, Decimal)):
                c.value = float(val)
                c.number_format = '#,##0.00'
                c.alignment = Alignment(horizontal='right', vertical='center')
            else:
                c.value = str(val) if val is not None else ''
                c.alignment = Alignment(horizontal='left', vertical='center')
            c.font = font_total
            c.fill = fill_total
            c.border = total_border
        ws.row_dimensions[current_row].height = 22
        current_row += 1

    # Auto-adjust column widths
    for col in ws.columns:
        col_letter = get_column_letter(col[0].column)
        max_len = 0
        for cell in col:
            # Skip merged banner rows in measurement
            if cell.row in (1, 2, 3):
                continue
            if cell.value:
                max_len = max(max_len, len(str(cell.value)))
        ws.column_dimensions[col_letter].width = max(max_len + 4, 12)

    buf = io.BytesIO()
    wb.save(buf)
    buf.seek(0)

    filename = f"{report_type}_{timezone.localdate().strftime('%Y%m%d')}.xlsx"
    response = HttpResponse(
        buf.getvalue(),
        content_type='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'
    )
    response['Content-Disposition'] = f'attachment; filename="{filename}"'
    return response


# =========================================================================
# PDF EXPORT
# =========================================================================
def export_report_to_pdf(report_type, report_data):
    """
    Generate an elegant, printable PDF document for any financial report.
    """
    buf = io.BytesIO()

    # Determine orientation: wide reports use Landscape
    wide_reports = {'transaction_statement', 'shop_rental_income', 'pending_rent', 'tenant_payment_history'}
    pagesize = landscape(A4) if report_type in wide_reports else A4

    doc = SimpleDocTemplate(
        buf,
        pagesize=pagesize,
        rightMargin=24,
        leftMargin=24,
        topMargin=24,
        bottomMargin=24
    )

    styles = getSampleStyleSheet()
    title_style = ParagraphStyle(
        'DocTitle',
        parent=styles['Heading1'],
        fontName='Helvetica-Bold',
        fontSize=15,
        leading=18,
        textColor=colors.HexColor('#1E3A8A'),
        alignment=0
    )
    meta_style = ParagraphStyle(
        'DocMeta',
        parent=styles['Normal'],
        fontName='Helvetica',
        fontSize=8.5,
        leading=11,
        textColor=colors.HexColor('#64748B')
    )
    cell_style = ParagraphStyle(
        'CellText',
        parent=styles['Normal'],
        fontName='Helvetica',
        fontSize=8,
        leading=10
    )
    cell_style_bold = ParagraphStyle(
        'CellTextBold',
        parent=styles['Normal'],
        fontName='Helvetica-Bold',
        fontSize=8,
        leading=10
    )

    story = []

    # Title Banner
    title_text = report_data.get('title', 'Financial Report')
    story.append(Paragraph(f"<b>Rental CRM — {title_text}</b>", title_style))

    # Meta
    generated_at = timezone.localtime().strftime('%d %b %Y, %I:%M %p')
    meta_text = f"Generated on: {generated_at} (Private Financial Record)"
    if report_data.get('date_from') or report_data.get('date_to'):
        df = report_data.get('date_from') or 'Start'
        dt = report_data.get('date_to') or 'Present'
        meta_text += f" &bull; Date Range: {df} to {dt}"
    if report_data.get('shop'):
        meta_text += f" &bull; Shop: {report_data['shop'].name_or_number}"
    story.append(Paragraph(meta_text, meta_style))
    story.append(Spacer(1, 12))

    # Build Table
    headers, rows, totals = _get_report_table_data(report_type, report_data)

    table_data = []
    # Header row
    table_data.append([Paragraph(f"<b>{h}</b>", ParagraphStyle('TH', parent=cell_style_bold, textColor=colors.whitesmoke)) for h in headers])

    # Rows
    for row in rows:
        formatted_row = []
        for val in row:
            if isinstance(val, (int, float, Decimal)):
                txt = _format_currency(val)
                p = Paragraph(f"<para align='right'>{txt}</para>", cell_style)
            elif isinstance(val, datetime.date):
                p = Paragraph(f"<para align='center'>{val.strftime('%d-%b-%Y')}</para>", cell_style)
            else:
                p = Paragraph(str(val) if val is not None else '', cell_style)
            formatted_row.append(p)
        table_data.append(formatted_row)

    # Totals row
    if totals:
        formatted_totals = []
        for val in totals:
            if isinstance(val, (int, float, Decimal)):
                txt = _format_currency(val)
                p = Paragraph(f"<para align='right'><b>{txt}</b></para>", cell_style_bold)
            else:
                p = Paragraph(f"<b>{val}</b>", cell_style_bold)
            formatted_totals.append(p)
        table_data.append(formatted_totals)

    # Style Table
    t = Table(table_data, repeatRows=1)
    ts = [
        ('BACKGROUND', (0, 0), (-1, 0), colors.HexColor('#1E3A8A')),
        ('ALIGN', (0, 0), (-1, -1), 'LEFT'),
        ('VALIGN', (0, 0), (-1, -1), 'MIDDLE'),
        ('BOTTOMPADDING', (0, 0), (-1, -1), 4),
        ('TOPPADDING', (0, 0), (-1, -1), 4),
        ('GRID', (0, 0), (-1, -1), 0.5, colors.HexColor('#CBD5E1')),
    ]
    # Alternating row background
    for i in range(1, len(rows) + 1):
        if i % 2 == 0:
            ts.append(('BACKGROUND', (0, i), (-1, i), colors.HexColor('#F8FAFC')))

    # Total row styling
    if totals:
        total_idx = len(table_data) - 1
        ts.extend([
            ('BACKGROUND', (0, total_idx), (-1, total_idx), colors.HexColor('#E2E8F0')),
            ('LINEABOVE', (0, total_idx), (-1, total_idx), 1, colors.HexColor('#475569')),
            ('LINEBELOW', (0, total_idx), (-1, total_idx), 1.5, colors.HexColor('#1E3A8A')),
        ])

    t.setStyle(TableStyle(ts))
    story.append(t)

    doc.build(story)
    buf.seek(0)

    filename = f"{report_type}_{timezone.localdate().strftime('%Y%m%d')}.pdf"
    response = HttpResponse(buf.getvalue(), content_type='application/pdf')
    response['Content-Disposition'] = f'attachment; filename="{filename}"'
    return response


# =========================================================================
# HELPER: MAPPING DATA FOR REPORTS
# =========================================================================
def _get_report_table_data(report_type, data):
    """
    Transforms the specialized dictionary from reports.py into
    (headers, rows, totals) suitable for Excel and PDF output.
    """
    headers = []
    rows = []
    totals = None

    if report_type == 'monthly_income':
        headers = ['Date', 'Shop', 'Category', 'Description', 'Method', 'Reference #', 'Amount (₹)']
        for it in data.get('items', []):
            rows.append([
                it['date'],
                it['shop_name'],
                it['category_display'],
                it['description'],
                it['payment_method'],
                it['reference_number'],
                it['amount']
            ])
        totals = ['TOTAL INCOME', '', '', '', '', f"{len(rows)} items", data.get('total_income', Decimal('0.00'))]

    elif report_type == 'monthly_expense':
        headers = ['Date', 'Shop / Unit', 'Category', 'Description', 'Method', 'Reference #', 'Amount (₹)']
        for it in data.get('items', []):
            rows.append([
                it['date'],
                it['shop_name'],
                it['category_display'],
                it['description'],
                it['payment_method'],
                it['reference_number'],
                it['amount']
            ])
        totals = ['TOTAL EXPENSES', '', '', '', '', f"{len(rows)} items", data.get('total_expenses', Decimal('0.00'))]

    elif report_type == 'yearly_income_expense':
        headers = ['Month', 'Actual Income (₹)', 'Actual Expenses (₹)', 'Net Operating Margin (₹)']
        for m in data.get('months', []):
            rows.append([
                m['month_name'],
                m['income'],
                m['expenses'],
                m['net_margin']
            ])
        totals = [
            f"FULL YEAR {data.get('year')}",
            data.get('total_income', Decimal('0.00')),
            data.get('total_expenses', Decimal('0.00')),
            data.get('net_operating_income', Decimal('0.00'))
        ]

    elif report_type == 'shop_rental_income':
        headers = ['Shop', 'Tenant', 'Status', 'Asking Rent (₹)', 'Billed (₹)', 'Collected (₹)', 'Pending (₹)', 'Collection %']
        for s in data.get('shops', []):
            rows.append([
                s['shop_name'],
                s['tenant_name'],
                s['rental_status'],
                s['monthly_rent'],
                s['total_billed'],
                s['total_collected'],
                s['pending_rent'],
                f"{s['collection_rate']}%"
            ])
        totals = [
            'GRAND TOTALS', '', '', '',
            data.get('grand_total_billed', Decimal('0.00')),
            data.get('grand_total_collected', Decimal('0.00')),
            data.get('grand_total_pending', Decimal('0.00')),
            f"{data.get('overall_collection_rate', 0.0)}%"
        ]

    elif report_type == 'tenant_payment_history':
        headers = ['Date', 'Tenant', 'Contact', 'Shop', 'Month', 'Method', 'Reference #', 'Amount (₹)', 'Recorded By']
        for p in data.get('payments', []):
            rows.append([
                p['payment_date'],
                p['tenant_name'],
                p['tenant_phone'],
                p['shop_name'],
                p['billing_month'],
                p['payment_method'],
                p['reference_number'],
                p['amount'],
                p['recorded_by']
            ])
        totals = ['TOTAL PAID', '', '', '', '', '', f"{len(rows)} records", data.get('total_paid', Decimal('0.00')), '']

    elif report_type == 'pending_rent':
        headers = ['Shop', 'Tenant', 'Phone', 'Billing Month', 'Due Date', 'Days Overdue', 'Amount Due (₹)', 'Amount Paid (₹)', 'Pending Balance (₹)', 'Status']
        for c in data.get('charges', []):
            rows.append([
                c['shop_name'],
                c['tenant_name'],
                c['tenant_phone'],
                c['billing_month'],
                c['due_date'],
                c['days_overdue'],
                c['amount_due'],
                c['amount_paid'],
                c['pending_amount'],
                c['status_display']
            ])
        totals = [
            'TOTAL PENDING', '', '', '', '', f"{len(rows)} charges",
            data.get('total_amount_due', Decimal('0.00')),
            data.get('total_amount_paid', Decimal('0.00')),
            data.get('total_pending_amount', Decimal('0.00')),
            ''
        ]

    elif report_type == 'expense_category':
        headers = ['Expense Category', 'Transactions Count', 'Total Paid (₹)', '% of Total Expenses']
        for c in data.get('categories', []):
            rows.append([
                c['category_display'],
                c['count'],
                c['total_amount'],
                f"{c['percentage']}%"
            ])
        totals = ['GRAND TOTAL', data.get('count', 0), data.get('total_expenses', Decimal('0.00')), '100.0%']

    elif report_type == 'transaction_statement':
        headers = ['Date', 'Reference', 'Description', 'Type', 'Category', 'Shop', 'Method', 'Inflow (₹)', 'Outflow (₹)', 'Balance (₹)']
        for r in data.get('statement_rows', []):
            rows.append([
                r['date'],
                r['reference'],
                r['description'],
                r['type_display'],
                r['category_display'],
                r['shop_name'],
                r['payment_method'],
                r['inflow'] if r['inflow'] > Decimal('0.00') else '',
                r['outflow'] if r['outflow'] > Decimal('0.00') else '',
                r['running_balance']
            ])
        totals = [
            'CLOSING BALANCE', '', '', '', '', '', 'Totals:',
            data.get('total_inflow', Decimal('0.00')),
            data.get('total_outflow', Decimal('0.00')),
            data.get('closing_balance', Decimal('0.00'))
        ]

    elif report_type == 'security_deposit':
        headers = ['Shop', 'Current Tenant', 'Deposits Received (₹)', 'Deposits Refunded (₹)', 'Net Outstanding Held (₹)']
        for d in data.get('deposits', []):
            rows.append([
                d['shop_name'],
                d['tenant_name'],
                d['deposit_received'],
                d['deposit_refunded'],
                d['net_held']
            ])
        totals = [
            'TOTAL LIABILITY HELD', '',
            data.get('total_received', Decimal('0.00')),
            data.get('total_refunded', Decimal('0.00')),
            data.get('total_liability_held', Decimal('0.00'))
        ]

    return headers, rows, totals
