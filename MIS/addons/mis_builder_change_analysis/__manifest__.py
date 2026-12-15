{
    "name": "MIS Builder Change Analysis",
    "version": "20.0.1.0.0",
    "summary": "Resolve MIS KPI expressions to their query attributions",
    "category": "Reporting",
    "license": "AGPL-3",
    "depends": ["mis_builder_variance", "purchase", "stock"],
    "data": [
        "views/purchase_order_line_change_analysis_views.xml",
        "views/mis_report_instance_change_analysis_views.xml",
    ],
    "assets": {
        "web.assets_backend": [
            "mis_builder_change_analysis/static/src/js/change_analysis_utils.js",
            "mis_builder_change_analysis/static/src/js/change_analysis_dialog.js",
            "mis_builder_change_analysis/static/src/xml/change_analysis_dialog.xml",
        ],
        "web.assets_unit_tests": [
            "mis_builder_change_analysis/static/tests/change_analysis_utils.test.js",
        ],
    },
    "installable": True,
    "application": False,
}
