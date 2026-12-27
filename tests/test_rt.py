from unittest.mock import Mock, patch

import rt.exceptions as rt_exceptions
from argus.incident.ticket.base import TicketCreationException, TicketPluginException
from django.test import SimpleTestCase, override_settings

from argus_ticket_rt import RequestTrackerPlugin


class RequestTrackerTicketPluginTests(SimpleTestCase):
    @override_settings(
        TICKET_ENDPOINT="https://example.com/",
        TICKET_AUTHENTICATION_SECRET={"password": "value"},
        TICKET_INFORMATION={"queue": "value"},
    )
    def test_import_settings_raises_error_when_username_is_missing_from_ticket_authentication_secret(
        self,
    ):
        rt_plugin = RequestTrackerPlugin()

        with self.assertRaises(TicketPluginException):
            rt_plugin.import_settings()

    @override_settings(
        TICKET_ENDPOINT="https://example.com/",
        TICKET_AUTHENTICATION_SECRET={"username": "value"},
        TICKET_INFORMATION={"queue": "value"},
    )
    def test_import_settings_raises_error_when_password_is_missing_from_ticket_authentication_secret(
        self,
    ):
        rt_plugin = RequestTrackerPlugin()

        with self.assertRaises(TicketPluginException):
            rt_plugin.import_settings()

    @override_settings(
        TICKET_ENDPOINT="https://example.com/",
        TICKET_AUTHENTICATION_SECRET={"username": "value", "password": "value"},
        TICKET_INFORMATION={"key": "value"},
    )
    def test_import_settings_raises_error_when_queue_is_missing_from_ticket_information(
        self,
    ):
        rt_plugin = RequestTrackerPlugin()

        with self.assertRaises(TicketPluginException):
            rt_plugin.import_settings()


@override_settings(
    TICKET_ENDPOINT="https://example.com/",
    TICKET_AUTHENTICATION_SECRET={"token": "value"},
    TICKET_INFORMATION={"queue": "value"},
)
class CreateTicketErrorHandlingTests(SimpleTestCase):
    def setUp(self):
        rt_patcher = patch("argus_ticket_rt.Rt")
        self.rt_client = rt_patcher.start().return_value
        self.addCleanup(rt_patcher.stop)

        self.serialized_incident = {
            "start_time": "2011-11-11T11:11:11+02:00",
            "end_time": "2011-11-11T11:11:12+02:00",
            "details_url": "https://uninett.no/api/alerts/12345/",
            "argus_url": "https://argus.example.com/incidents/10101",
            "description": "Netbox 11 <12345> down.",
            "tags": [],
        }

    def test_given_unexpected_response_to_queue_check_then_raise_ticket_creation_exception(
        self,
    ):
        error = "Received status code 502 instead of 200."
        self.rt_client.queues.get.side_effect = rt_exceptions.UnexpectedResponseError(
            error
        )

        with self.assertRaisesMessage(TicketCreationException, error):
            RequestTrackerPlugin.create_ticket(self.serialized_incident)

    def test_given_missing_permission_to_create_ticket_then_raise_ticket_creation_exception(
        self,
    ):
        self.rt_client.tickets.create.side_effect = rt_exceptions.NotAllowedError()

        with self.assertRaisesMessage(TicketCreationException, "permissions"):
            RequestTrackerPlugin.create_ticket(self.serialized_incident)

    def test_given_other_error_on_ticket_creation_then_raise_ticket_plugin_exception(
        self,
    ):
        error = "Something broke"
        self.rt_client.tickets.create.side_effect = RuntimeError(error)

        with self.assertRaisesMessage(TicketPluginException, error):
            RequestTrackerPlugin.create_ticket(self.serialized_incident)


class GetTicketIdentifierTests(SimpleTestCase):
    def test_get_ticket_identifier_returns_ticket_id_for_valid_url(
        self,
    ):
        ticket_url = "https://example.com/Ticket/Display.html?id=123"
        rt_plugin = RequestTrackerPlugin()
        incident = Mock(ticket_url=ticket_url)

        ticket_identifier = rt_plugin.get_ticket_identifier(incident=incident)
        self.assertEqual(ticket_identifier, "123")

    def test_get_ticket_identifier_returns_ticket_url_for_url_not_following_format(
        self,
    ):
        ticket_url = "https://example.com/123"
        rt_plugin = RequestTrackerPlugin()
        incident = Mock(ticket_url=ticket_url)

        ticket_identifier = rt_plugin.get_ticket_identifier(incident=incident)
        self.assertEqual(ticket_identifier, ticket_url)


class TransformSerializedTagsIntoLookupDictTests(SimpleTestCase):
    def test_given_serialized_tags_then_return_lookup_dict(self):
        tags = RequestTrackerPlugin.group_tag_values_by_key(
            [
                {
                    "added_by": 1,
                    "added_time": "2026-11-10T10:47:15.454401+01:00",
                    "tag": "host=switch1.example.com",
                },
                {
                    "added_by": 1,
                    "added_time": "2026-11-10T10:47:15.455349+01:00",
                    "tag": "host=switch2.example.com",
                },
                {
                    "added_by": 1,
                    "added_time": "2026-11-10T10:47:15.455925+01:00",
                    "tag": "service=CNaaS",
                },
            ]
        )
        self.assertEqual(
            tags,
            {
                "host": ["switch1.example.com", "switch2.example.com"],
                "service": ["CNaaS"],
            },
        )


class GetCustomFieldsTests(SimpleTestCase):
    def setUp(self):
        self.serialized_incident = {
            "pk": 10101,
            "start_time": "2011-11-11T11:11:11+02:00",
            "end_time": "2011-11-11T11:11:12+02:00",
            "source": {
                "pk": 11,
                "name": "Uninett GW 3",
                "type": {"name": "nav"},
                "user": 12,
                "base_url": "https://somenav.somewhere.com",
            },
            "source_incident_id": "12345",
            "details_url": "https://uninett.no/api/alerts/12345/",
            "description": "Netbox 11 <12345> down.",
            "ticket_url": "https://tickettracker.com/tickets/987654/",
            "tags": [
                {
                    "added_by": 12,
                    "added_time": "2011-11-11T11:11:11.111111+02:00",
                    "tag": "object=Netbox 4",
                },
                {
                    "added_by": 12,
                    "added_time": "2011-11-11T11:11:11.111111+02:00",
                    "tag": "problem_type=boxDown",
                },
                {
                    "added_by": 200,
                    "added_time": "2020-08-10T11:26:14.550951+02:00",
                    "tag": "color=red",
                },
            ],
            "stateful": True,
            "open": False,
            "acked": False,
        }

    def _add_tag_to_serialized_incident(self, tag: str):
        self.serialized_incident["tags"].append(
            {
                "added_by": 200,
                "added_time": "2020-08-10T11:26:14.550951+02:00",
                "tag": tag,
            }
        )

    def test_given_set_custom_fields_then_return_set_values(self):
        ticket_information = {
            "custom_fields_set": {
                "name": "value",
            }
        }

        custom_fields, missing_fields = RequestTrackerPlugin.get_custom_fields(
            ticket_information, self.serialized_incident
        )

        self.assertEqual(custom_fields, {"name": "value"})
        self.assertFalse(missing_fields)

    def test_given_mapping_from_fields_then_return_values_from_incident(self):
        ticket_information = {
            "custom_fields_mapping": {
                "start_of_case": "start_time",
            }
        }

        custom_fields, missing_fields = RequestTrackerPlugin.get_custom_fields(
            ticket_information, self.serialized_incident
        )

        self.assertEqual(custom_fields, {"start_of_case": "2011-11-11T11:11:11"})
        self.assertFalse(missing_fields)

    def test_given_mapping_from_tags_with_single_value_then_return_list_with_single_value_from_incident(
        self,
    ):
        ticket_information = {
            "custom_fields_mapping": {
                "problem": {"tag": "problem_type"},
            }
        }

        custom_fields, missing_fields = RequestTrackerPlugin.get_custom_fields(
            ticket_information, self.serialized_incident
        )

        self.assertEqual(custom_fields, {"problem": ["boxDown"]})
        self.assertFalse(missing_fields)

    def test_given_mapping_from_tags_with_multiple_values_then_return_list_of_values_from_incident(
        self,
    ):
        self._add_tag_to_serialized_incident("problem_type=another_problem")

        ticket_information = {
            "custom_fields_mapping": {
                "problem": {"tag": "problem_type"},
            }
        }

        custom_fields, missing_fields = RequestTrackerPlugin.get_custom_fields(
            ticket_information, self.serialized_incident
        )
        self.assertEqual(custom_fields, {"problem": ["boxDown", "another_problem"]})
        self.assertFalse(missing_fields)

    def test_given_mapping_from_tag_with_equal_sign_then_return_correctly_split_tag(
        self,
    ):
        self._add_tag_to_serialized_incident("url=https://example.com/?a=b")
        ticket_information = {
            "custom_fields_mapping": {
                "link": {"tag": "url"},
            }
        }

        custom_fields, missing_fields = RequestTrackerPlugin.get_custom_fields(
            ticket_information, self.serialized_incident
        )
        self.assertEqual(custom_fields, {"link": ["https://example.com/?a=b"]})
        self.assertFalse(missing_fields)

    def test_given_mapping_from_tag_with_comma_then_return_correctly_split_tag(
        self,
    ):
        self._add_tag_to_serialized_incident("aid=ABCD-1,/abc=1-frequency=XYZ,AB_CDEF")
        ticket_information = {
            "custom_fields_mapping": {
                "id": {"tag": "aid"},
            }
        }

        custom_fields, missing_fields = RequestTrackerPlugin.get_custom_fields(
            ticket_information, self.serialized_incident
        )
        self.assertEqual(custom_fields, {"id": ["ABCD-1,/abc=1-frequency=XYZ,AB_CDEF"]})
        self.assertFalse(missing_fields)

    def test_given_mapping_from_missing_field_then_return_missing_fields(self):
        ticket_information = {
            "custom_fields_mapping": {
                "start_of_case": "non_existing_field",
            }
        }

        custom_fields, missing_fields = RequestTrackerPlugin.get_custom_fields(
            ticket_information, self.serialized_incident
        )

        self.assertEqual(missing_fields, ["non_existing_field"])
        self.assertFalse(custom_fields)

    def test_given_mapping_from_missing_tag_then_return_missing_fields(self):
        ticket_information = {
            "custom_fields_mapping": {
                "problem": {"tag": "non_existing_tag"},
            }
        }

        custom_fields, missing_fields = RequestTrackerPlugin.get_custom_fields(
            ticket_information, self.serialized_incident
        )

        self.assertEqual(missing_fields, ["non_existing_tag"])
        self.assertFalse(custom_fields)
