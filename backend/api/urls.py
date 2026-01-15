from django.urls import path
from . import views
from . import views, reports

urlpatterns = [
    path('chat/', views.chat, name='chat'),
    path('end-session/', views.end_session, name='end_session'),
    path('stats/', views.stats, name='stats'),
    path('health/', views.health_check, name='health_check'),

    # Report generation endpoints
    path('reports/summary/csv/', reports.generate_summary_report_csv, name='summary_report_csv'),
    path('reports/summary/excel/', reports.generate_summary_report_excel, name='summary_report_excel'),
    path('reports/crisis/csv/', reports.generate_crisis_report_csv, name='crisis_report_csv'),
    path('reports/mothers/csv/', reports.generate_mothers_report_csv, name='mothers_report_csv'),
]
