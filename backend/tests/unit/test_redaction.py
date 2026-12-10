from app.security.redaction import redact


def test_redacts_identifiers_but_keeps_task_information():
    t = ("Email me at jane.doe@example.com or call (617) 555-0142. Send $1,200 deposit by Zelle to @janedoe-12 or "
         "Cash App $JaneD. My SSN is 123-45-6789, card 4111 1111 1111 1111, routing number 021000021, account "
         "number 123456789012, passport number X1234567. Lease starts 09/01/2027 at 249 Commonwealth Ave.")
    r = redact(t)
    for secret in ["jane.doe@example.com", "555-0142", "@janedoe-12", "$JaneD", "123-45-6789", "4111 1111 1111 1111",
                   "021000021", "123456789012", "X1234567"]:
        assert secret not in r.text, secret
    for kept in ["$1,200", "Zelle", "Cash App", "09/01/2027", "249 Commonwealth Ave", "deposit"]:
        assert kept in r.text, kept
    assert r.counts["EMAIL"] == 1 and r.counts["SSN"] == 1 and r.counts["CARD_NUMBER"] == 1


def test_non_luhn_digit_runs_are_not_treated_as_cards():
    assert "1234 5678 9012 3456" in redact("Order 1234 5678 9012 3456").text
