"""İngilizce ölçümün belgeleri. Bütün şirket, kişi ve değerler kurgusaldır.

HP-350 kılavuzu bilerek HP-200 kılavuzuna benzer: aynı başlıklar, farklı değerler. Arama yanlış pompanın değerini getirirse sonuç yanlış çıkar.
"""

import random

HP350 = [
    (1, "1. General Information", [
        "The HP-350 is a hydraulic transfer pump for mineral oil based fluids. This manual applies to serial numbers HP350-0400 and above.",
        "Read this manual before installation. Keep a copy near the pump at all times.",
    ]),
    (1, "2. Technical Data", [
        "The values below apply at a fluid temperature of 40 °C.",
        ("table", [["Property", "Value"],
                   ["Maximum operating pressure", "40 bar"],
                   ["Nominal flow rate", "21 m³/h"],
                   ["Motor power", "15 kW"],
                   ["Ambient temperature", "-20 °C to 50 °C"],
                   ["Noise level at 1 m", "78 dB(A)"],
                   ["Weight without oil", "236 kg"]]),
        "Do not operate the pump above the maximum operating pressure. The relief valve is factory set to 43 bar and must not be adjusted.",
    ]),
    (1, "3. Installation", [
        "Mount the pump on a level concrete base with six M20 anchor bolts. Tighten the bolts to 320 Nm.",
        "Leave at least 800 mm of free space on the motor side for cooling and service access.",
        "The suction line must be no longer than 2.5 m and must include a strainer with a mesh size of 90 µm.",
    ]),
    (1, "4. Commissioning", [
        "Fill the gearbox with 3.2 litres of ISO VG 68 oil before the first start. Check the direction of rotation by switching the motor on for less than one second.",
        "Run the pump without load for 25 minutes, then increase the pressure in steps of 8 bar.",
    ]),
    (1, "5. Maintenance", [
        "Regular maintenance is required to keep the warranty valid. Record every service in the log book.",
        ("table", [["Task", "Interval"],
                   ["Check for leaks", "Daily"],
                   ["Clean the suction strainer", "Every 300 operating hours"],
                   ["Change the gearbox oil", "Every 1,500 operating hours"],
                   ["Check the coupling alignment", "Every 3,000 operating hours"],
                   ["Replace the shaft seal", "Every 6,000 operating hours"]]),
        "Always disconnect the power supply and release the pressure before opening the pump.",
    ]),
    (1, "6. Storage", [
        "If the pump is stored for longer than 3 months, turn the shaft by hand every 2 weeks. Store the pump indoors, in a dry room.",
    ]),
    (1, "7. Troubleshooting", [
        ("table", [["Symptom", "Possible cause", "Action"],
                   ["Pump does not deliver", "Air in the suction line", "Tighten connections and vent the line"],
                   ["Pressure too low", "Relief valve does not close", "Contact the service partner"],
                   ["Loud noise", "Coupling out of alignment", "Check and correct the coupling alignment"],
                   ["Oil leak at the shaft", "Worn shaft seal", "Replace the shaft seal"]]),
    ]),
    (1, "8. Warranty", [
        "The warranty period is 24 months from the date of commissioning, but no longer than 30 months from the date of delivery.",
        "The warranty is void if parts not approved by the manufacturer are used.",
    ]),
]

MERLIN = [
    (1, "Article 1: Parties", [
        "1.1 This agreement is made on 3 February 2026 between Example Aircraft Parts Inc. (the “Buyer”) and Merlin Alloys Ltd. (the “Supplier”).",
        "1.2 Notices are valid only if they are sent in writing to the addresses listed in Annex 1.",
    ]),
    (1, "Article 2: Scope", [
        "2.1 The Supplier manufactures and delivers 12 tonnes of 7075-T6 aluminium plate with a thickness of 25 mm.",
        "2.2 Each lot is accompanied by a mill certificate that states the chemical composition and the mechanical properties of the plates.",
    ]),
    (1, "Article 3: Price", [
        "3.1 The unit price is EUR 9,450 per tonne. The total price of the agreement is EUR 113,400. Value added tax is not included.",
        "3.2 Packaging is included in the unit price. Freight is charged separately at cost.",
    ]),
    (1, "Article 4: Payment", [
        "4.1 The Buyer makes an advance payment of 15% of the total price within 10 days of signature.",
        "4.2 The remaining amount of each invoice is paid within 45 days of receipt of the invoice.",
        "4.3 Invoices without the mill certificate are returned unpaid.",
    ]),
    (1, "Article 5: Delivery", [
        "5.1 The first lot of 5 tonnes is delivered within 8 weeks of the order date, the second lot of 7 tonnes within 14 weeks.",
        "5.2 The Supplier announces each shipment at least 3 working days in advance.",
    ]),
    (1, "Article 6: Late Delivery", [
        "6.1 For each full week of delay the Supplier pays 0.75% of the price of the delayed lot.",
        "6.2 The total penalty may not exceed 6% of the price of the delayed lot.",
    ]),
    (1, "Article 7: Inspection and Warranty", [
        "7.1 The Buyer inspects each lot within 15 working days of its arrival.",
        "7.2 The warranty period is 18 months from the date of acceptance.",
        "7.3 The Supplier replaces defective plates free of charge within 20 days of written notice.",
    ]),
    (1, "Article 8: Confidentiality", [
        "8.1 Drawings and prices may not be disclosed to third parties. This obligation continues for 4 years after the end of the agreement.",
    ]),
    (1, "Article 9: Termination", [
        "9.1 Either party may terminate the agreement by giving 60 days' written notice.",
        "9.2 Plates that have already been accepted are paid for in full.",
    ]),
    (1, "Article 10: Disputes", [
        "10.1 Disputes that cannot be settled by negotiation within 30 days are referred to arbitration in Vienna.",
    ]),
]

INSPECTION = [
    (1, "INCOMING INSPECTION REPORT", [
        "Report No: IR-2026-057",
        "Date: 9 March 2026",
        "Purchase Order: PO-88214",
        "Supplier: Merlin Alloys Ltd.",
        "Material: 7075-T6 aluminium plate, 25 mm",
        "Quantity received: 64 plates. Sample size: 8 plates.",
    ]),
    (2, "Results", [
        ("table", [["Characteristic", "Requirement", "Measured", "Result"],
                   ["Thickness", "24.7 to 25.3 mm", "25.1 mm", "Accepted"],
                   ["Hardness", "at least 150 HB", "156 HB", "Accepted"],
                   ["Flatness", "at most 0.8 mm", "1.1 mm", "Rejected"],
                   ["Surface roughness", "at most 1.6 µm", "1.2 µm", "Accepted"]]),
        "The flatness limit was exceeded on 5 of the 8 sampled plates. No cracks or corrosion were found.",
    ]),
    (2, "Decision", [
        "The lot is placed on hold and stored in bay Q-7. It must not be released to production.",
        "The supplier must submit a corrective action report within 12 working days.",
        "If the plates cannot be straightened, the lot is returned at the supplier's expense.",
    ]),
]

CRANE = [
    (1, "OVERHEAD CRANE: SAFETY RULES", [
        "Notice No: SN-19",
        "1. The safe working load is 3.2 tonnes. Never lift more than this.",
        "2. The maximum travel speed with a load is 20 metres per minute.",
        "3. Check the hook and the wire rope before every shift.",
        "4. A full inspection by an authorised company is carried out every 6 months.",
        "5. Keep at least 4 metres away from a suspended load.",
        "6. Only trained operators may use the crane. Training is repeated every 2 years.",
        "7. Report faults to the maintenance desk on extension 4417.",
    ]),
]

# Kalem, uyduğu pompa. Soruda geçen satırlar PARTS_FIXED'dedir; ötekilerin değeri sabit tohumla üretilir.
_PARTS = [(d, p) for d in (
    "Shaft seal", "Gearbox oil seal", "Suction strainer", "Relief valve", "Coupling insert", "Coupling hub", "Drive gear", "Driven gear", "Main bearing",
    "Bearing housing", "Pressure gauge", "Drain plug", "Vent valve", "Motor fan", "Fan cover", "Terminal box", "Inspection cover", "Cover gasket",
    "Base frame", "Anchor bolt set", "Suction flange", "Discharge flange") for p in ("HP-200", "HP-350")]
_PARTS_FIXED = {("Shaft seal", "HP-200"): ("84.50", "3 weeks"), ("Shaft seal", "HP-350"): ("126.00", "5 weeks"),
                ("Suction flange", "HP-200"): ("61.80", "2 weeks"), ("Suction flange", "HP-350"): ("97.40", "9 weeks")}


def parts() -> list[list[str]]:
    r = random.Random(11)
    rows = [["Part no.", "Description", "Fits", "Unit price (EUR)", "Lead time"]]
    for i, key in enumerate(_PARTS):
        price, lead = _PARTS_FIXED.get(key) or (f"{r.randrange(1200, 98000, 10) / 100:.2f}", f"{r.choice([1, 2, 4, 6, 7, 8])} weeks")
        rows.append([f"P-{4100 + 7 * i}", *key, price, lead.replace("1 weeks", "1 week")])
    return rows


PARTS_NOTE = "Prices are in euros and do not include value added tax. The list is valid from 1 March 2026."
PARTS_END = "Orders below EUR 250 are charged a handling fee of EUR 35."
