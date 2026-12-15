{
    "name": "MIS Builder Automatic Variance",
    "author": "Local Customization",
    "version": "20.0.1.0.0",
    "summary": "Automatically add a KPI comparison column in comparison mode",
    "category": "Reporting",
    "license": "AGPL-3",
    "depends": ["mis_builder"],
    "data": [
        "views/mis_report_instance_views.xml",
    ],
    "assets": {
        "web.assets_backend": [
            "mis_builder_variance/static/src/js/variance_chart_dialog.js",
            "mis_builder_variance/static/src/xml/variance_chart_dialog.xml",
        ],
    },
    "installable": True,
    "application": False,
}
