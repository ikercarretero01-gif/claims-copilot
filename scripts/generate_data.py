"""Genera los datos sintéticos de Nórtica Seguros: clientes, pólizas y siniestros.

Es determinista (semilla fija): ejecutarlo dos veces produce exactamente los
mismos datos, así que los emails de prueba y las evaluaciones pueden referirse
a clientes concretos sin que cambien.

    python scripts/generate_data.py
"""

import json
import random
from datetime import date, timedelta
from pathlib import Path

from faker import Faker

from claims_copilot.domain.catalog import AUTO_PLANS, DEDUCTIBLES, HOME_PLANS, Coverage
from claims_copilot.domain.models import Claim, ClaimStatus, Customer, Policy, PolicyStatus, Vehicle

SEED = 2026
REFERENCE_DATE = date(2026, 11, 20)  # "hoy" para los datos: fijo para que no cambien
N_CUSTOMERS = 50
OUT = Path(__file__).resolve().parents[1] / "data"

fake = Faker("es_ES")
Faker.seed(SEED)
rng = random.Random(SEED)

VEHICLES = [
    ("Seat", "Ibiza"), ("Seat", "León"), ("Volkswagen", "Golf"), ("Renault", "Clio"),
    ("Peugeot", "208"), ("Toyota", "Corolla"), ("Kia", "Sportage"), ("Dacia", "Sandero"),
    ("Hyundai", "Tucson"), ("Citroën", "C3"), ("Ford", "Focus"), ("Tesla", "Model 3"),
]

CLAIM_TEMPLATES: dict[Coverage, list[str]] = {
    Coverage.WATER_DAMAGE: [
        "Rotura de tubería en la cocina con daños en suelo y muebles.",
        "Filtración desde el piso superior que ha dañado el techo del baño.",
        "Fuga en la lavadora que ha afectado al parqué del pasillo.",
    ],
    Coverage.FIRE: ["Incendio en la cocina originado en la vitrocerámica."],
    Coverage.GLASS: ["Rotura del cristal de la ventana del salón."],
    Coverage.THEFT_HOME: ["Robo con forzamiento de la puerta principal; sustracción de joyas y un portátil."],
    Coverage.WEATHER: ["Daños en el tejado por fuertes rachas de viento durante la tormenta."],
    Coverage.ELECTRICAL: ["Subida de tensión que ha averiado el frigorífico y el televisor."],
    Coverage.HOME_LIABILITY: ["Daños por agua causados al vecino del piso inferior."],
    Coverage.VOLUNTARY_LIABILITY: ["Colisión por alcance a otro vehículo en una rotonda."],
    Coverage.MANDATORY_LIABILITY: ["Golpe a un vehículo estacionado al maniobrar en un aparcamiento."],
    Coverage.WINDOWS: ["Impacto de una piedra en la luna delantera en autopista."],
    Coverage.THEFT_CAR: ["Robo del vehículo estacionado en la vía pública."],
    Coverage.OWN_DAMAGE: ["Salida de vía con daños en el lateral derecho del vehículo."],
    Coverage.ROADSIDE: ["Avería del motor; solicitud de grúa."],
}

PENDING_DOCS = {
    Coverage.WATER_DAMAGE: ["fotografías de los daños", "factura de reparación de la fontanería"],
    Coverage.THEFT_HOME: ["copia de la denuncia", "facturas de los objetos sustraídos"],
    Coverage.THEFT_CAR: ["copia de la denuncia"],
    Coverage.VOLUNTARY_LIABILITY: ["parte amistoso firmado por ambas partes"],
    Coverage.MANDATORY_LIABILITY: ["parte amistoso firmado por ambas partes"],
    Coverage.OWN_DAMAGE: ["presupuesto del taller"],
}


def spanish_plate() -> str:
    letters = "BCDFGHJKLMNPRSTVWXYZ"  # las matrículas españolas no usan vocales, Ñ ni Q
    return f"{rng.randint(0, 9999):04d} {''.join(rng.choice(letters) for _ in range(3))}"


def make_customer(i: int) -> Customer:
    name = fake.name()
    user = fake.unique.user_name()
    return Customer(
        id=f"C{i:04d}",
        full_name=name,
        nif=fake.nif(),
        email=f"{user}@example.com",  # dominio reservado: nunca será un email real
        phone=fake.phone_number(),
        iban=fake.iban(),
        address=" ".join(fake.street_address().split()).replace(" ,", ","),
        postal_code=fake.postcode(),
        city=fake.city(),
        customer_since=REFERENCE_DATE - timedelta(days=rng.randint(30, 365 * 12)),
    )


def policy_dates(customer: Customer) -> tuple[date, date, PolicyStatus]:
    """La mayoría vigentes; algunas vencidas, anuladas o recién contratadas."""
    roll = rng.random()
    if roll < 0.08:  # vencida
        start = REFERENCE_DATE - timedelta(days=rng.randint(400, 700))
        return start, start + timedelta(days=364), PolicyStatus.EXPIRED
    if roll < 0.12:  # anulada
        start = REFERENCE_DATE - timedelta(days=rng.randint(60, 300))
        return start, start + timedelta(days=364), PolicyStatus.CANCELLED
    if roll < 0.18:  # recién contratada (señal de posible fraude si hay siniestro pronto)
        start = REFERENCE_DATE - timedelta(days=rng.randint(3, 20))
        return start, start + timedelta(days=364), PolicyStatus.ACTIVE
    start = REFERENCE_DATE - timedelta(days=rng.randint(30, 360))
    return start, start + timedelta(days=364), PolicyStatus.ACTIVE


def make_home_policy(customer: Customer, n: int) -> Policy:
    plan = rng.choices(list(HOME_PLANS), weights=[3, 5, 2])[0]
    start, end, status = policy_dates(customer)
    return Policy(
        policy_number=f"NH-{100000 + n}",
        customer_id=customer.id,
        line="hogar",
        plan=plan,
        status=status,
        start_date=start,
        end_date=end,
        annual_premium=round(rng.uniform(140, 460), 2),
        deductible=DEDUCTIBLES[plan],
        coverages=HOME_PLANS[plan],
        insured_address=f"{customer.address}, {customer.postal_code} {customer.city}",
        building_sum=rng.randrange(90_000, 320_000, 5_000),
        contents_sum=rng.randrange(15_000, 90_000, 5_000),
    )


def make_auto_policy(customer: Customer, n: int) -> Policy:
    plan = rng.choices(list(AUTO_PLANS), weights=[3, 4, 3])[0]
    start, end, status = policy_dates(customer)
    make, model = rng.choice(VEHICLES)
    return Policy(
        policy_number=f"NA-{200000 + n}",
        customer_id=customer.id,
        line="auto",
        plan=plan,
        status=status,
        start_date=start,
        end_date=end,
        annual_premium=round(rng.uniform(240, 980), 2),
        deductible=DEDUCTIBLES[plan],
        coverages=AUTO_PLANS[plan],
        vehicle=Vehicle(make=make, model=model, plate=spanish_plate(), year=rng.randint(2010, 2026)),
    )


def make_claim(policy: Policy, n: int) -> Claim:
    options = [c for c in policy.coverages if c in CLAIM_TEMPLATES]
    coverage = rng.choice(options)
    occurred = max(policy.start_date, REFERENCE_DATE - timedelta(days=rng.randint(3, 120)))
    reported = occurred + timedelta(days=rng.randint(0, 5))
    status = rng.choice(list(ClaimStatus))
    pending = PENDING_DOCS.get(coverage, ["fotografías de los daños"]) if status == ClaimStatus.PENDING_DOCS else []
    prefix = "HG" if policy.line == "hogar" else "AU"
    return Claim(
        claim_number=f"{occurred.year}-{prefix}-{n:04d}",
        policy_number=policy.policy_number,
        customer_id=policy.customer_id,
        occurred_on=occurred,
        reported_on=reported,
        coverage=coverage,
        description=rng.choice(CLAIM_TEMPLATES[coverage]),
        status=status,
        estimated_amount=round(rng.uniform(120, 6500), 2),
        last_update=min(REFERENCE_DATE, reported + timedelta(days=rng.randint(1, 40))),
        pending_documents=pending,
    )


def main() -> None:
    customers = [make_customer(i) for i in range(1, N_CUSTOMERS + 1)]
    policies: list[Policy] = []
    for c in customers:
        has_home, has_auto = rng.random() < 0.75, rng.random() < 0.6
        if not (has_home or has_auto):
            has_home = True
        if has_home:
            policies.append(make_home_policy(c, len(policies) + 1))
        if has_auto:
            policies.append(make_auto_policy(c, len(policies) + 1))

    # Los siniestros históricos solo sobre pólizas vigentes, para que la fecha
    # del siniestro siempre caiga dentro del periodo de cobertura.
    eligible = [
        p for p in policies
        if p.status == PolicyStatus.ACTIVE and p.start_date < REFERENCE_DATE - timedelta(days=3)
    ]
    claims = [make_claim(p, 100 + i) for i, p in enumerate(rng.sample(eligible, 25))]

    OUT.mkdir(exist_ok=True)
    for name, items in [("customers", customers), ("policies", policies), ("claims", claims)]:
        data = [item.model_dump(mode="json") for item in items]
        (OUT / f"{name}.json").write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"{len(customers)} clientes, {len(policies)} pólizas, {len(claims)} siniestros -> {OUT}")


if __name__ == "__main__":
    main()
