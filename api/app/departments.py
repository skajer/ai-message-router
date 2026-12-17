"""Działy i ich zakres. Jedyne miejsce do zmiany, gdy dojdzie dział albo zmieni się podział."""

from typing import Literal, get_args

# Literal, a nie Enum: Enum trafia do schematu narzędzia jako `$ref`, a Literal jako zwykła lista adresów,
# z której mały model w próbach wybierał pewniej.
Department = Literal[
    "human-resources@example.com",
    "help-desk@example.com",
    "it@example.com",
    "kadry@example.com",
    "other@example.com",
] #Dozwolone działy jako typ. Pydantic-ai buduje z niego opis narzędzia dla modelu i odrzuca każdą wartość spoza tej listy
FALLBACK: Department = "other@example.com"

# Z tych opisów powstaje instrukcja dla modelu.
DESCRIPTIONS: dict[Department, str] = {
    "help-desk@example.com": (
        "something the user already has is broken or they need help using it: "
        "computer, printer, phone, monitor, password, login, e-mail client, VPN or an application not working."
    ),
    "it@example.com": (
        "changes and infrastructure: new accounts, granting access or permissions, buying hardware or licences, "
        "installing or deploying software, servers, network, integrations, security incidents."
    ),
    "kadry@example.com": (
        "personnel administration: leave (urlop), sick leave (L4), payslips, salary payment, employment contracts, "
        "certificates of employment, taxes (PIT), social insurance (ZUS), working time."
    ),
    "human-resources@example.com": (
        "people and development: recruitment, job applications, referrals, training, onboarding, "
        "performance reviews, benefits, conflicts, harassment, wellbeing."
    ),
    "other@example.com": (
        "everything else: unclear messages, spam, greetings, sales offers, customers, invoices, "
        "office and building matters."
    ),
}
assert set(DESCRIPTIONS) == set(get_args(Department)), "Każdy dział musi mieć opis"
