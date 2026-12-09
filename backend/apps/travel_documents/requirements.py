from apps.travel_documents.domain import DocumentType, Requirement


def demo_requirements_for_trip(*, origin_country_code, destination_country_code):
    """
    Minimal demo-only dataset.

    It checks passport expiry for international demo routes.
    It does NOT determine visa requirements or permission to enter.
    """
    if origin_country_code == destination_country_code:
        return ()

    return (
        Requirement(
            document_type=DocumentType.PASSPORT,
            min_validity_months_after_travel=0,
            how_to_obtain=(
                "Demo-only rule. Confirm passport and entry requirements "
                "with the relevant official authorities."
            ),
        ),
    )
