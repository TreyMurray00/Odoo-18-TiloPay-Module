# Part of Odoo. See LICENSE file for full copyright and licensing details.

import requests
import logging

from odoo import _, fields, models
from odoo.exceptions import ValidationError

from odoo.addons.payment_tilopay.const import API_URL, PROVIDER_CODE

_logger = logging.getLogger(__name__)


class PaymentProvider(models.Model):
    _inherit = 'payment.provider'

    code = fields.Selection(
        selection_add=[(PROVIDER_CODE, "Tilopay")], ondelete={PROVIDER_CODE: 'set default'}
    )
    tilopay_api_key = fields.Char(string="Tilopay API Key", required_if_provider='tilopay', groups='base.group_system')
    tilopay_api_user = fields.Char(string="Tilopay API User", required_if_provider='tilopay', groups='base.group_system')
    tilopay_password = fields.Char(string="Tilopay Password", required_if_provider='tilopay', groups='base.group_system')

    def _get_supported_currencies(self):
        """ Override of `payment` to return the supported currencies. """
        supported_currencies = super()._get_supported_currencies()
        if self.code == PROVIDER_CODE:
            supported_currencies = supported_currencies.filtered(
                lambda c: c.name in ['USD', 'CRC', 'TTD']
            )
        return supported_currencies

    def _get_default_payment_method_id(self):
        self.ensure_one()
        if self.code != PROVIDER_CODE:
            return super()._get_default_payment_method_id()
        return self.env.ref('payment_tilopay.payment_method_tilopay').id

    def _get_redirect_form_view(self, is_validation=False):
        self.ensure_one()
        if self.code != PROVIDER_CODE:
            return super()._get_redirect_form_view(is_validation)
        return self.env.ref('payment_tilopay.redirect_form')

    def _tilopay_make_request(self, endpoint, payload=None, method='POST'):
        """ Make a request to the Tilopay API.

        :param str endpoint: The endpoint to be reached.
        :param dict payload: The payload of the request.
        :param str method: The HTTP method of the request.
        :return: The JSON-formatted content of the response.
        :rtype: dict
        """
        self.ensure_one()
        
        # Authenticate first
        token = self._tilopay_login()
        
        url = f"{API_URL}{endpoint}"
        headers = {
            'Authorization': f'Bearer {token}',
            'Content-Type': 'application/json',
            'Accept': 'application/json',
        }
        
        try:
            _logger.info("Tilopay API Request: %s %s Payload: %s", method, url, payload)
            response = requests.request(method, url, json=payload, headers=headers, timeout=10)
            response.raise_for_status()
        except requests.exceptions.RequestException as e:
            raise ValidationError("Tilopay: " + _("Could not communicate with the API: %s", e))
        
        return response.json()

    def _tilopay_login(self):
        """ Login to Tilopay API and return the token. """
        url = f"{API_URL}/login"
        payload = {
            'apiuser': self.tilopay_api_user,
            'password': self.tilopay_password,
        }
        try:
            response = requests.post(url, json=payload, timeout=10)
            response.raise_for_status()
            data = response.json()
            # The token key might be 'access_token' or 'token', checking both
            return data.get('access_token') or data.get('token')
        except requests.exceptions.RequestException as e:
            raise ValidationError("Tilopay: " + _("Could not authenticate with the API: %s", e))
