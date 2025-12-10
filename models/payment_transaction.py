# Part of Odoo. See LICENSE file for full copyright and licensing details.

import logging

from werkzeug import urls

from odoo import _, api, models
from odoo.exceptions import ValidationError

from odoo.addons.payment import utils as payment_utils
from odoo.addons.payment_tilopay.const import PROVIDER_CODE
from odoo.addons.payment_tilopay.controllers.main import TilopayController

_logger = logging.getLogger(__name__)


class PaymentTransaction(models.Model):
    _inherit = 'payment.transaction'

    def _get_specific_rendering_values(self, processing_values):
        """ Override of `payment` to return the provider-specific rendering values.

        Note: self.ensure_one()

        :param dict processing_values: The generic and specific processing values of the transaction
        :return: The dict of provider-specific rendering values
        :rtype: dict
        """
        res = super()._get_specific_rendering_values(processing_values)
        if self.provider_code != PROVIDER_CODE:
            return res

        # Prepare data for the API call
        base_url = self.provider_id.get_base_url()
        return_url = urls.url_join(base_url, TilopayController._return_url)
        
        payload = {
            'key': self.provider_id.tilopay_api_key,
            'amount': str(self.amount),
            'currency': self.currency_id.name,
            'billToFirstName': self.partner_name.split(' ')[0] if self.partner_name else 'Guest',
            'billToLastName': ' '.join(self.partner_name.split(' ')[1:]) if self.partner_name and len(self.partner_name.split(' ')) > 1 else 'User',
            'billToAddress': self.partner_address or 'Unknown',
            'billToCity': self.partner_city or 'Unknown',
            'billToState': self.partner_state_id.code if self.partner_state_id else 'NA',
            'billToZipPostCode': self.partner_zip or '00000',
            'billToCountry': self.partner_country_id.code or 'US',
            'billToTelephone': self.partner_phone or '00000000',
            'billToEmail': self.partner_email or 'email@example.com',
            'orderNumber': self.reference,
            'redirect': return_url,
            'platform': 'odoo',
        }
        
        _logger.info("Tilopay Request Payload: %s", payload)
        
        response_data = self.provider_id._tilopay_make_request('/processPayment', payload=payload)
        redirect_url = response_data.get('url')
        
        if not redirect_url:
             raise ValidationError("Tilopay: " + _("No redirect URL received from API."))

        # Parse the URL to separate base and parameters
        parsed_url = urls.url_parse(redirect_url)
        url_params = parsed_url.decode_query()
        base_action_url = redirect_url.split('?')[0]

        return {
            'api_url': base_action_url,
            'url_params': url_params,
        }

    def _get_tx_from_notification_data(self, provider_code, notification_data):
        """ Override of `payment` to find the transaction from the notification data.

        :param str provider_code: The code of the provider that handled the transaction
        :param dict notification_data: The notification data sent by the provider
        :return: The transaction if found
        :rtype: recordset of `payment.transaction`
        :raise: ValidationError if the transaction could not be found
        """
        tx = super()._get_tx_from_notification_data(provider_code, notification_data)
        if provider_code != PROVIDER_CODE or len(tx) == 1:
            return tx

        reference = notification_data.get('reference') or notification_data.get('order')
        if not reference:
            raise ValidationError("Tilopay: " + _("Received data with missing reference."))

        tx = self.search([('reference', '=', reference), ('provider_code', '=', PROVIDER_CODE)])
        if not tx:
            raise ValidationError(
                "Tilopay: " + _("No transaction found matching reference %s.", reference)
            )
        return tx

    def _process_notification_data(self, notification_data):
        """ Override of `payment` to process the transaction based on the notification data.

        Note: self.ensure_one()

        :param dict notification_data: The notification data sent by the provider
        :return: None
        """
        super()._process_notification_data(notification_data)
        if self.provider_code != PROVIDER_CODE:
            return

        if notification_data.get('wp_cancel') == 'yes':
            self._set_canceled()
            return

        status = notification_data.get('status')
        if status == 'success':
            self._set_done()
        elif status == 'pending':
            self._set_pending()
        else:
            self._set_error(_("Payment failed or canceled."))
