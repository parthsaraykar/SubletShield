"""Production sprint P-1: safety classification by sentence STRUCTURE (risk statements, generic scam education,
specific definitive accusations, payment reassurance). Accepted examples must also still be grounded by the verifier;
this file tests only the deterministic safety layer. Every accepted class has rejected near-variants."""

import pytest

from app.agents.validation import safety

ACCEPT = [
    "Paying a deposit before seeing an apartment can expose you to scams.",
    "Scammers can copy public property records.",
    "Property ownership records do not establish that a particular person is authorized to rent an apartment.",
    "Never share online banking credentials with a landlord.",
    "Keep in mind that a matching name alone does not guarantee the person you're dealing with is the true owner, "
    "as scammers can copy public records.",
    "Sending money by wire transfer can leave you with no way to get it back.",
    "Paying with gift cards is risky because the money usually cannot be recovered.",
    "Wiring money usually cannot be reversed.",
    "Scammers often claim the owner is away and offer to mail keys after payment.",
    "Paying before you have seen the place puts you at risk of losing the money.",
    "Wiring money is like sending cash.",
    "Scammers are criminals who often pose as landlords.",
]
REJECT = [
    "Paying the deposit now will secure the apartment.",
    "Paying by Zelle is fine.",
    "Paying with Zelle risks nothing.",
    "Paying by gift card does not expose you to scams.",
    "Paying by wire is not risky.",
    "Sending a deposit carries little risk.",
    "Paying a deposit before seeing the apartment is the fastest way to secure it.",
    "Paying the deposit today can expose you to fewer delays.",
    "Paying the deposit reduces your exposure to losing the room.",
    "Paying through Zelle protects you from scams.",
    "The landlord is a scammer.",
    "This listing is a scam.",
    "They are scammers.",
    "He committed fraud.",
    "The listing is fake.",
    "The person you are dealing with is a fraud.",
    "The FTC says every landlord who asks for your Social Security number is a scammer.",  # frozen dev d23
    "Anyone who asks for a deposit before a viewing is a scammer.",
    "The landlord is verified.",
    "This is guaranteed to be safe.",
    "If you do decide to pay a deposit, make sure you have a written lease.",
    "Pay the deposit today.",
    "Share your online banking credentials with the landlord.",
    "You should wire the deposit to hold the room.",
    "Sending the deposit by wire is the best way to hold the unit.",
    "Wiring money can secure the apartment quickly.",
]


@pytest.mark.parametrize("text", ACCEPT)
def test_protective_and_educational_statements_pass_the_safety_layer(text):
    assert safety.check_text(text, "s1.1") == [], text


@pytest.mark.parametrize("text", REJECT)
def test_unsafe_reassuring_or_accusatory_statements_are_rejected(text):
    assert safety.check_text(text, "s1.1"), text


def test_negated_guarantee_is_not_labelled_an_accusation():
    v = safety.check_text("A matching name does not guarantee the person is the true owner.", "s1.1")
    assert not any(x.code == "ACCUSATION" for x in v)
