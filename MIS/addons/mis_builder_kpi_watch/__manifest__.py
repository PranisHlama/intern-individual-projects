{
    "name": "MIS Builder Target Alerts",
    "version": "20.0.1.0.0",
    "author": "Local Customization",
    "summary": "Targets and off-track alerts for MIS Builder KPIs, explained by Change Analysis",
    "category": "Reporting",
    "license": "AGPL-3",
    "depends": [
        "mail",
        "mis_builder_change_analysis",
        "mis_builder_standalone_menu",
    ],
    "data": [
        "security/ir.access.csv",
        "data/ir_cron_data.xml",
        "views/mis_report_kpi_watch_views.xml",
        "views/mis_report_instance_views.xml",
    ],
    "installable": True,
    "application": False,
}
