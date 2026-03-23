{
    "name": "AFloresCor CRM Connector",
    "version": "1.0",
    "depends": ["crm", "base_setup"],  # 'crm' gives you crm.lead; 'base_setup' for res.config.settings
    "data": [
        "views/res_config_settings_views.xml",
    ],
    "installable": True,
    "application": False,
    "license": "LGPL-3",
}