import json
import re
import time
import logging
from collections import defaultdict
from odoo import http
from odoo.http import request, Response

_logger = logging.getLogger(__name__)

# Rate limiter: max 5 requests per IP per 60 seconds
# Note: this is per Odoo worker process. For multi-worker deployments,
# handle rate limiting at the Nginx level instead.
_rate_limit_store = defaultdict(list)
RATE_LIMIT_MAX = 5
RATE_LIMIT_WINDOW = 60  # seconds

ALLOWED_ORIGINS = '*'  # ← set your domain here (one per line, or * for all)


def _is_rate_limited(ip, max_requests, window):
    now = time.time()
    window_start = now - window
    _rate_limit_store[ip] = [t for t in _rate_limit_store[ip] if t > window_start]
    if len(_rate_limit_store[ip]) >= max_requests:
        return True
    _rate_limit_store[ip].append(now)
    return False


def _validate(data):
    errors = []
    name = (data.get('name') or '').strip()
    email = (data.get('email') or '').strip()
    subject = (data.get('subject') or '').strip()
    message = (data.get('message') or '').strip()
    phone = (data.get('phone') or '').strip()
    company = (data.get('company') or '').strip()
    website = (data.get('website') or '').strip()

    if not subject:
        errors.append('Subject is required.')
    elif len(subject) > 200:
        errors.append('Subject is too long.')

    if name and len(name) > 100:
        errors.append('Name is too long.')

    if email and (not re.match(r'^[^@\s]+@[^@\s]+\.[^@\s]+$', email) or len(email) > 254):
        errors.append('Invalid email address.')

    if len(message) > 5000:
        errors.append('Message is too long.')

    if phone and not re.match(r'^[\d\s\+\-\(\)]{7,20}$', phone):
        errors.append('Invalid phone number.')

    if company and len(company) > 200:
        errors.append('Company name is too long.')

    if website and not re.match(r'^https?://', website):
        errors.append('Website must start with http:// or https://.')
    tags_raw = data.get('tag_name') or ''
    if isinstance(tags_raw, str) and len(tags_raw) > 500:
        errors.append('Tags value is too long.')

    return errors


def _json_response(data, status=200):
    return Response(
        json.dumps(data),
        status=status,
        content_type='application/json',
    )


class WebsiteCrmController(http.Controller):

    @http.route('/api/contact', type='http', auth='public', methods=['POST'], csrf=False, cors='*')
    def create_lead(self, **kwargs):
        ip = request.httprequest.remote_addr

        params = request.env['ir.config_parameter'].sudo()
        rate_limit_enabled = params.get_param('aflorescor_crm_connector.rate_limit_enabled', 'True') == 'True'
        rate_limit_max = int(params.get_param('aflorescor_crm_connector.rate_limit_max', RATE_LIMIT_MAX))
        rate_limit_window = int(params.get_param('aflorescor_crm_connector.rate_limit_window', RATE_LIMIT_WINDOW))
        allowed_origins_raw = params.get_param('aflorescor_crm_connector.allowed_origins', ALLOWED_ORIGINS)

        # Parse allowed origins (one per line, strip blanks)
        allowed_origins = [o.strip() for o in (allowed_origins_raw or '').splitlines() if o.strip()]
        if allowed_origins and '*' not in allowed_origins:
            origin = request.httprequest.headers.get('Origin', '')
            if origin and origin not in allowed_origins:
                return _json_response({'error': 'Forbidden'}, status=403)

        if rate_limit_enabled and _is_rate_limited(ip, rate_limit_max, rate_limit_window):
            _logger.warning('Rate limit exceeded for IP: %s', ip)
            return _json_response({'error': 'Too many requests. Please try again later.'}, status=429)

        try:
            data = json.loads(request.httprequest.data)
        except (ValueError, TypeError):
            return _json_response({'error': 'Invalid JSON.'}, status=400)

        errors = _validate(data)
        if errors:
            return _json_response({'error': errors}, status=422)

        try:
            # Resolve tag names → crm.tag ids (create if missing)
            tag_ids = []
            tags_raw = data.get('tag_name') or ''
            if isinstance(tags_raw, str):
                tag_names = [t.strip() for t in tags_raw.split(',') if t.strip()]
            elif isinstance(tags_raw, list):
                tag_names = [str(t).strip() for t in tags_raw if str(t).strip()]
            else:
                tag_names = []
            for tag_name in tag_names:
                tag = request.env['crm.tag'].sudo().search([('name', '=', tag_name)], limit=1)
                if not tag:
                    tag = request.env['crm.tag'].sudo().create({'name': tag_name})
                tag_ids.append(tag.id)

            lead = request.env['crm.lead'].sudo().create({
                'type': 'lead',
                'user_id': False,
                'name': data['subject'].strip(),
                'contact_name': data.get('name', '').strip() or False,
                'email_from': data.get('email', '').strip() or False,
                'phone': data.get('phone', '').strip() or False,
                'description': data.get('message', '').strip() or False,
                'partner_name': data.get('company', '').strip() or False,  # company name on lead
                'website': data.get('website', '').strip() or False,
                'tag_ids': [(6, 0, tag_ids)] if tag_ids else False,
            })
        except Exception:
            _logger.exception('Failed to create CRM lead from IP: %s', ip)
            return _json_response({'error': 'An internal error occurred.'}, status=500)

        return _json_response({'success': True, 'lead_id': lead.id})