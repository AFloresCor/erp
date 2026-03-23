from odoo import api, fields, models


class ResConfigSettings(models.TransientModel):
    _inherit = 'res.config.settings'

    # Text field: config_parameter shortcut doesn't support Text, so we
    # handle persistence manually via get_values / set_values below.
    crm_connector_allowed_origins = fields.Text(
        string='Allowed CORS Origins',
        default='*',
        help='One origin per line. Use * to allow all origins. Example:\nhttps://app.example.com\nhttps://other.example.com',
    )
    crm_connector_rate_limit_enabled = fields.Boolean(
        string='Enable Rate Limiting',
        default=True,
        config_parameter='aflorescor_crm_connector.rate_limit_enabled',
        help='Limit the number of requests a single IP can make within a time window.',
    )
    crm_connector_rate_limit_max = fields.Integer(
        string='Max Requests per Window',
        default=5,
        config_parameter='aflorescor_crm_connector.rate_limit_max',
        help='Maximum number of requests a single IP can make within the time window.',
    )
    crm_connector_rate_limit_window = fields.Integer(
        string='Rate Limit Window (seconds)',
        default=60,
        config_parameter='aflorescor_crm_connector.rate_limit_window',
        help='Duration in seconds over which the request count is measured.',
    )

    @api.model
    def get_values(self):
        res = super().get_values()
        param = self.env['ir.config_parameter'].sudo()
        res['crm_connector_allowed_origins'] = param.get_param(
            'aflorescor_crm_connector.allowed_origins', '*'
        )
        return res

    def set_values(self):
        super().set_values()
        self.env['ir.config_parameter'].sudo().set_param(
            'aflorescor_crm_connector.allowed_origins',
            self.crm_connector_allowed_origins or '*',
        )
