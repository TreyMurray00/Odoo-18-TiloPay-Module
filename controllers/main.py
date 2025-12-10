# Part of Odoo. See LICENSE file for full copyright and licensing details.

import logging
import pprint

from odoo import http
from odoo.http import request

_logger = logging.getLogger(__name__)


class TilopayController(http.Controller):
    _return_url = '/payment/tilopay/return'
    _webhook_url = '/payment/tilopay/webhook'

    @http.route(_return_url, type='http', auth='public', methods=['GET', 'POST'], csrf=False, save_session=False)
    def tilopay_return(self, **data):
        """ Process the data returned by Tilopay after redirection. """
        _logger.info("handling redirection from Tilopay with data:\n%s", pprint.pformat(data))
        request.env['payment.transaction'].sudo()._handle_notification_data('tilopay', data)
        return request.redirect('/payment/status')

    @http.route(_webhook_url, type='http', auth='public', methods=['POST'], csrf=False)
    def tilopay_webhook(self, **data):
        """ Process the notification data sent by Tilopay to the webhook. """
        _logger.info("handling webhook from Tilopay with data:\n%s", pprint.pformat(data))
        request.env['payment.transaction'].sudo()._handle_notification_data('tilopay', data)
        return 'OK'
