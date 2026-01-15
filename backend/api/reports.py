# backend/api/reports.py

from django.http import HttpResponse, JsonResponse
from django.utils import timezone
from django.db.models import Count, Avg, Sum, Q
from datetime import timedelta, datetime
import csv
import json
from io import BytesIO
from .models import Mother, ChatSession, Intent, Message, Analytics, CrisisAlert

# Install these packages: pip install openpyxl reportlab
try:
    from openpyxl import Workbook
    from openpyxl.styles import Font, PatternFill, Alignment, Border, Side
    from openpyxl.chart import BarChart, PieChart, LineChart, Reference
    EXCEL_AVAILABLE = True
except ImportError:
    EXCEL_AVAILABLE = False

try:
    from reportlab.lib import colors
    from reportlab.lib.pagesizes import letter, A4
    from reportlab.platypus import SimpleDocTemplate, Table, TableStyle, Paragraph, Spacer, PageBreak, Image
    from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
    from reportlab.lib.units import inch
    from reportlab.lib.enums import TA_CENTER, TA_RIGHT, TA_LEFT
    PDF_AVAILABLE = True
except ImportError:
    PDF_AVAILABLE = False


def get_date_range(period='week'):
    """Get date range based on period"""
    end_date = timezone.now()
    
    if period == 'today':
        start_date = end_date.replace(hour=0, minute=0, second=0, microsecond=0)
    elif period == 'week':
        start_date = end_date - timedelta(days=7)
    elif period == 'month':
        start_date = end_date - timedelta(days=30)
    elif period == 'quarter':
        start_date = end_date - timedelta(days=90)
    elif period == 'year':
        start_date = end_date - timedelta(days=365)
    else:
        start_date = end_date - timedelta(days=7)
    
    return start_date, end_date


def generate_summary_report_csv(request):
    """Generate CSV summary report"""
    period = request.GET.get('period', 'week')
    start_date, end_date = get_date_range(period)
    
    # Create CSV response
    response = HttpResponse(content_type='text/csv')
    response['Content-Disposition'] = f'attachment; filename="chatbot_summary_{period}_{end_date.strftime("%Y%m%d")}.csv"'
    
    writer = csv.writer(response)
    
    # Header
    writer.writerow(['Postpartum Mental Health Chatbot - Summary Report'])
    writer.writerow([f'Period: {start_date.strftime("%Y-%m-%d")} to {end_date.strftime("%Y-%m-%d")}'])
    writer.writerow([f'Generated: {timezone.now().strftime("%Y-%m-%d %H:%M:%S")}'])
    writer.writerow([])
    
    # Overall Statistics
    writer.writerow(['OVERALL STATISTICS'])
    writer.writerow(['Metric', 'Value'])
    
    total_mothers = Mother.objects.filter(last_visit__range=[start_date, end_date]).count()
    total_sessions = ChatSession.objects.filter(started_at__range=[start_date, end_date]).count()
    total_messages = Message.objects.filter(timestamp__range=[start_date, end_date]).count()
    active_sessions = ChatSession.objects.filter(is_active=True).count()
    
    writer.writerow(['Total Mothers', total_mothers])
    writer.writerow(['Total Sessions', total_sessions])
    writer.writerow(['Total Messages', total_messages])
    writer.writerow(['Active Sessions', active_sessions])
    
    # Average metrics
    avg_duration = ChatSession.objects.filter(
        started_at__range=[start_date, end_date],
        duration_minutes__isnull=False
    ).aggregate(Avg('duration_minutes'))['duration_minutes__avg'] or 0
    
    avg_messages = total_messages / total_sessions if total_sessions > 0 else 0
    
    writer.writerow(['Average Session Duration (minutes)', f'{avg_duration:.2f}'])
    writer.writerow(['Average Messages per Session', f'{avg_messages:.2f}'])
    writer.writerow([])
    
    # Language Distribution
    writer.writerow(['LANGUAGE DISTRIBUTION'])
    writer.writerow(['Language', 'Sessions', 'Percentage'])
    
    en_sessions = ChatSession.objects.filter(started_at__range=[start_date, end_date], language='en').count()
    sw_sessions = ChatSession.objects.filter(started_at__range=[start_date, end_date], language='sw').count()
    total_lang = en_sessions + sw_sessions
    
    writer.writerow(['English', en_sessions, f'{(en_sessions/total_lang*100) if total_lang > 0 else 0:.1f}%'])
    writer.writerow(['Swahili', sw_sessions, f'{(sw_sessions/total_lang*100) if total_lang > 0 else 0:.1f}%'])
    writer.writerow([])
    
    # Sentiment Analysis
    writer.writerow(['SENTIMENT ANALYSIS'])
    writer.writerow(['Sentiment', 'Count', 'Percentage'])
    
    messages_in_period = Message.objects.filter(timestamp__range=[start_date, end_date], role='user')
    total_user_messages = messages_in_period.count()
    
    positive = messages_in_period.filter(sentiment='positive').count()
    neutral = messages_in_period.filter(sentiment='neutral').count()
    negative = messages_in_period.filter(sentiment='negative').count()
    
    writer.writerow(['Positive', positive, f'{(positive/total_user_messages*100) if total_user_messages > 0 else 0:.1f}%'])
    writer.writerow(['Neutral', neutral, f'{(neutral/total_user_messages*100) if total_user_messages > 0 else 0:.1f}%'])
    writer.writerow(['Negative', negative, f'{(negative/total_user_messages*100) if total_user_messages > 0 else 0:.1f}%'])
    writer.writerow([])
    
    # Top Intents
    writer.writerow(['TOP CONVERSATION TOPICS'])
    writer.writerow(['Intent', 'Occurrences'])
    
    top_intents = Intent.objects.order_by('-total_occurrences')[:10]
    for intent in top_intents:
        writer.writerow([intent.get_name_display(), intent.total_occurrences])
    writer.writerow([])
    
    # Crisis Alerts
    writer.writerow(['CRISIS ALERTS'])
    writer.writerow(['Severity', 'Count', 'Reviewed', 'Unreviewed'])
    
    crisis_alerts = CrisisAlert.objects.filter(detected_at__range=[start_date, end_date])
    
    for severity in ['high', 'medium', 'low']:
        alerts = crisis_alerts.filter(severity=severity)
        reviewed = alerts.filter(reviewed=True).count()
        unreviewed = alerts.filter(reviewed=False).count()
        writer.writerow([severity.upper(), alerts.count(), reviewed, unreviewed])
    
    writer.writerow([])
    writer.writerow(['Total Crisis Alerts', crisis_alerts.count()])
    writer.writerow(['Unreviewed Alerts', crisis_alerts.filter(reviewed=False).count()])
    
    return response


def generate_summary_report_excel(request):
    """Generate Excel summary report with charts"""
    if not EXCEL_AVAILABLE:
        return HttpResponse("Excel library not installed. Run: pip install openpyxl", status=500)
    
    period = request.GET.get('period', 'week')
    start_date, end_date = get_date_range(period)
    
    # Create workbook
    wb = Workbook()
    
    # Styles
    header_fill = PatternFill(start_color="4472C4", end_color="4472C4", fill_type="solid")
    header_font = Font(bold=True, color="FFFFFF", size=12)
    title_font = Font(bold=True, size=16)
    subtitle_font = Font(bold=True, size=14)
    
    # === SUMMARY SHEET ===
    ws_summary = wb.active
    ws_summary.title = "Summary"
    
    # Title
    ws_summary['A1'] = 'Postpartum Mental Health Chatbot'
    ws_summary['A1'].font = title_font
    ws_summary['A2'] = f'Summary Report - {period.title()}'
    ws_summary['A2'].font = subtitle_font
    ws_summary['A3'] = f'{start_date.strftime("%Y-%m-%d")} to {end_date.strftime("%Y-%m-%d")}'
    ws_summary['A4'] = f'Generated: {timezone.now().strftime("%Y-%m-%d %H:%M:%S")}'
    
    # Overall Statistics
    ws_summary['A6'] = 'Overall Statistics'
    ws_summary['A6'].font = subtitle_font
    
    headers = ['Metric', 'Value']
    for col, header in enumerate(headers, start=1):
        cell = ws_summary.cell(row=7, column=col, value=header)
        cell.fill = header_fill
        cell.font = header_font
    
    total_mothers = Mother.objects.filter(last_visit__range=[start_date, end_date]).count()
    total_sessions = ChatSession.objects.filter(started_at__range=[start_date, end_date]).count()
    total_messages = Message.objects.filter(timestamp__range=[start_date, end_date]).count()
    active_sessions = ChatSession.objects.filter(is_active=True).count()
    
    avg_duration = ChatSession.objects.filter(
        started_at__range=[start_date, end_date],
        duration_minutes__isnull=False
    ).aggregate(Avg('duration_minutes'))['duration_minutes__avg'] or 0
    
    avg_messages = total_messages / total_sessions if total_sessions > 0 else 0
    
    stats = [
        ['Total Mothers', total_mothers],
        ['Total Sessions', total_sessions],
        ['Total Messages', total_messages],
        ['Active Sessions', active_sessions],
        ['Avg Session Duration (min)', f'{avg_duration:.2f}'],
        ['Avg Messages/Session', f'{avg_messages:.2f}'],
    ]
    
    for i, (metric, value) in enumerate(stats, start=8):
        ws_summary[f'A{i}'] = metric
        ws_summary[f'B{i}'] = value
    
    # Language Distribution
    row = 15
    ws_summary[f'A{row}'] = 'Language Distribution'
    ws_summary[f'A{row}'].font = subtitle_font
    
    row += 1
    for col, header in enumerate(['Language', 'Sessions', 'Percentage'], start=1):
        cell = ws_summary.cell(row=row, column=col, value=header)
        cell.fill = header_fill
        cell.font = header_font
    
    en_sessions = ChatSession.objects.filter(started_at__range=[start_date, end_date], language='en').count()
    sw_sessions = ChatSession.objects.filter(started_at__range=[start_date, end_date], language='sw').count()
    total_lang = en_sessions + sw_sessions
    
    row += 1
    ws_summary[f'A{row}'] = 'English'
    ws_summary[f'B{row}'] = en_sessions
    ws_summary[f'C{row}'] = f'{(en_sessions/total_lang*100) if total_lang > 0 else 0:.1f}%'
    
    row += 1
    ws_summary[f'A{row}'] = 'Swahili'
    ws_summary[f'B{row}'] = sw_sessions
    ws_summary[f'C{row}'] = f'{(sw_sessions/total_lang*100) if total_lang > 0 else 0:.1f}%'
    
    # === INTENTS SHEET ===
    ws_intents = wb.create_sheet("Top Topics")
    ws_intents['A1'] = 'Top Conversation Topics'
    ws_intents['A1'].font = title_font
    
    for col, header in enumerate(['Topic', 'Occurrences', 'Percentage'], start=1):
        cell = ws_intents.cell(row=3, column=col, value=header)
        cell.fill = header_fill
        cell.font = header_font
    
    top_intents = Intent.objects.order_by('-total_occurrences')[:15]
    total_occurrences = sum(i.total_occurrences for i in top_intents)
    
    for i, intent in enumerate(top_intents, start=4):
        ws_intents[f'A{i}'] = intent.get_name_display()
        ws_intents[f'B{i}'] = intent.total_occurrences
        ws_intents[f'C{i}'] = f'{(intent.total_occurrences/total_occurrences*100) if total_occurrences > 0 else 0:.1f}%'
    
    # Add bar chart
    chart = BarChart()
    chart.title = "Top Conversation Topics"
    chart.x_axis.title = "Topic"
    chart.y_axis.title = "Occurrences"
    
    data = Reference(ws_intents, min_col=2, min_row=3, max_row=3+len(top_intents))
    cats = Reference(ws_intents, min_col=1, min_row=4, max_row=3+len(top_intents))
    chart.add_data(data, titles_from_data=True)
    chart.set_categories(cats)
    chart.height = 15
    chart.width = 20
    ws_intents.add_chart(chart, "E3")
    
    # === CRISIS ALERTS SHEET ===
    ws_crisis = wb.create_sheet("Crisis Alerts")
    ws_crisis['A1'] = 'Crisis Alerts Summary'
    ws_crisis['A1'].font = title_font
    
    for col, header in enumerate(['Severity', 'Total', 'Reviewed', 'Unreviewed'], start=1):
        cell = ws_crisis.cell(row=3, column=col, value=header)
        cell.fill = header_fill
        cell.font = header_font
    
    crisis_alerts = CrisisAlert.objects.filter(detected_at__range=[start_date, end_date])
    
    row = 4
    for severity in ['high', 'medium', 'low']:
        alerts = crisis_alerts.filter(severity=severity)
        reviewed = alerts.filter(reviewed=True).count()
        unreviewed = alerts.filter(reviewed=False).count()
        
        ws_crisis[f'A{row}'] = severity.upper()
        ws_crisis[f'B{row}'] = alerts.count()
        ws_crisis[f'C{row}'] = reviewed
        ws_crisis[f'D{row}'] = unreviewed
        
        # Color code by severity
        if severity == 'high':
            ws_crisis[f'A{row}'].fill = PatternFill(start_color="FF0000", end_color="FF0000", fill_type="solid")
            ws_crisis[f'A{row}'].font = Font(color="FFFFFF", bold=True)
        elif severity == 'medium':
            ws_crisis[f'A{row}'].fill = PatternFill(start_color="FFA500", end_color="FFA500", fill_type="solid")
            ws_crisis[f'A{row}'].font = Font(color="FFFFFF", bold=True)
        else:
            ws_crisis[f'A{row}'].fill = PatternFill(start_color="FFFF00", end_color="FFFF00", fill_type="solid")
        
        row += 1
    
    # === DAILY ANALYTICS SHEET ===
    ws_daily = wb.create_sheet("Daily Analytics")
    ws_daily['A1'] = 'Daily Analytics'
    ws_daily['A1'].font = title_font
    
    for col, header in enumerate(['Date', 'Sessions', 'Mothers', 'Messages', 'Avg Duration', 'Crisis Alerts'], start=1):
        cell = ws_daily.cell(row=3, column=col, value=header)
        cell.fill = header_fill
        cell.font = header_font
    
    daily_analytics = Analytics.objects.filter(
        date__range=[start_date.date(), end_date.date()]
    ).order_by('-date')[:30]
    
    for i, analytics in enumerate(daily_analytics, start=4):
        ws_daily[f'A{i}'] = analytics.date.strftime('%Y-%m-%d')
        ws_daily[f'B{i}'] = analytics.total_sessions
        ws_daily[f'C{i}'] = analytics.total_mothers
        ws_daily[f'D{i}'] = analytics.total_messages
        ws_daily[f'E{i}'] = f'{analytics.avg_session_duration:.1f}'
        ws_daily[f'F{i}'] = analytics.crisis_alerts
    
    # Add line chart
    chart = LineChart()
    chart.title = "Daily Sessions Trend"
    chart.x_axis.title = "Date"
    chart.y_axis.title = "Sessions"
    
    data = Reference(ws_daily, min_col=2, min_row=3, max_row=3+len(daily_analytics))
    cats = Reference(ws_daily, min_col=1, min_row=4, max_row=3+len(daily_analytics))
    chart.add_data(data, titles_from_data=True)
    chart.set_categories(cats)
    chart.height = 10
    chart.width = 20
    ws_daily.add_chart(chart, "H3")
    
    # Adjust column widths
    for ws in [ws_summary, ws_intents, ws_crisis, ws_daily]:
        for column in ws.columns:
            max_length = 0
            column = [cell for cell in column]
            for cell in column:
                try:
                    if len(str(cell.value)) > max_length:
                        max_length = len(cell.value)
                except:
                    pass
            adjusted_width = (max_length + 2)
            ws.column_dimensions[column[0].column_letter].width = adjusted_width
    
    # Save to response
    response = HttpResponse(content_type='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet')
    response['Content-Disposition'] = f'attachment; filename="chatbot_report_{period}_{end_date.strftime("%Y%m%d")}.xlsx"'
    wb.save(response)
    
    return response


def generate_crisis_report_csv(request):
    """Generate detailed crisis alerts report"""
    period = request.GET.get('period', 'month')
    start_date, end_date = get_date_range(period)
    
    response = HttpResponse(content_type='text/csv')
    response['Content-Disposition'] = f'attachment; filename="crisis_alerts_{period}_{end_date.strftime("%Y%m%d")}.csv"'
    
    writer = csv.writer(response)
    
    # Header
    writer.writerow(['Crisis Alerts Report'])
    writer.writerow([f'Period: {start_date.strftime("%Y-%m-%d")} to {end_date.strftime("%Y-%m-%d")}'])
    writer.writerow([f'Generated: {timezone.now().strftime("%Y-%m-%d %H:%M:%S")}'])
    writer.writerow([])
    
    # Summary
    crisis_alerts = CrisisAlert.objects.filter(detected_at__range=[start_date, end_date])
    writer.writerow(['SUMMARY'])
    writer.writerow(['Total Alerts', crisis_alerts.count()])
    writer.writerow(['High Severity', crisis_alerts.filter(severity='high').count()])
    writer.writerow(['Medium Severity', crisis_alerts.filter(severity='medium').count()])
    writer.writerow(['Low Severity', crisis_alerts.filter(severity='low').count()])
    writer.writerow(['Reviewed', crisis_alerts.filter(reviewed=True).count()])
    writer.writerow(['Unreviewed', crisis_alerts.filter(reviewed=False).count()])
    writer.writerow([])
    
    # Detailed alerts
    writer.writerow(['DETAILED ALERTS'])
    writer.writerow(['Date/Time', 'Severity', 'Mother ID', 'Session ID', 'Keywords', 'Reviewed', 'Notes'])
    
    for alert in crisis_alerts.order_by('-detected_at'):
        writer.writerow([
            alert.detected_at.strftime('%Y-%m-%d %H:%M:%S'),
            alert.severity.upper(),
            str(alert.mother.id)[:8],
            str(alert.session.id)[:8],
            ', '.join(alert.keywords_found if isinstance(alert.keywords_found, list) else []),
            'Yes' if alert.reviewed else 'No',
            alert.notes[:100] if alert.notes else ''
        ])
    
    return response


def generate_mothers_report_csv(request):
    """Generate mothers activity report"""
    response = HttpResponse(content_type='text/csv')
    response['Content-Disposition'] = f'attachment; filename="mothers_report_{timezone.now().strftime("%Y%m%d")}.csv"'
    
    writer = csv.writer(response)
    
    # Header
    writer.writerow(['Mothers Activity Report'])
    writer.writerow([f'Generated: {timezone.now().strftime("%Y-%m-%d %H:%M:%S")}'])
    writer.writerow([])
    
    writer.writerow(['Mother ID', 'Sessions', 'Messages', 'Language', 'First Visit', 'Last Visit', 'Status'])
    
    mothers = Mother.objects.all().order_by('-last_visit')
    
    for mother in mothers:
        days_since_visit = (timezone.now() - mother.last_visit).days
        if days_since_visit == 0:
            status = 'Active'
        elif days_since_visit <= 7:
            status = 'Recent'
        else:
            status = 'Inactive'
        
        writer.writerow([
            str(mother.id)[:8],
            mother.session_count,
            mother.total_messages_sent,
            mother.preferred_language.upper(),
            mother.first_visit.strftime('%Y-%m-%d'),
            mother.last_visit.strftime('%Y-%m-%d'),
            status
        ])
    
    return response