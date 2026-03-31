import os
import pandas as pd


COLUMNS = [
    "cvr_nummer",
    "virksomhedsnavn",
    "branchekode",
    "branchetekst",
    "antal_ansatte",
    "loenomkostninger_dkk",
    "denominator_type",
    "denominator_dkk",
    "loen_ratio",
    "regnskabsaar",
    "adresse",
    "telefon",
    "email",
]


def export_csv(records: list, output_path: str) -> None:
    os.makedirs(os.path.dirname(output_path), exist_ok=True)
    df = pd.DataFrame(records, columns=COLUMNS)
    df = df.sort_values("loen_ratio", ascending=False)
    df.to_csv(output_path, index=False, encoding="utf-8-sig")
    print(f"\nExported {len(df)} companies to {output_path}")
