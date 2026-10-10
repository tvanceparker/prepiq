from decimal import Decimal, InvalidOperation

from app.services.utils.unit_conversion import convert_unit, normalize_unit


VALID_COMPONENT_TYPES = {"ingredient", "batch", "recipe"}
BATCH_COMPONENT_TYPES = {"ingredient", "batch"}


def normalize_component_type(component_type: str | None) -> str:
    normalized = (component_type or "ingredient").strip().lower()
    if normalized not in VALID_COMPONENT_TYPES:
        raise ValueError(
            f"Unsupported ingredient_type '{component_type}'. Expected one of: ingredient, batch, recipe."
        )
    return normalized


def normalize_batch_component_type(component_type: str | None) -> str:
    normalized = normalize_component_type(component_type)
    if normalized not in BATCH_COMPONENT_TYPES:
        raise ValueError(
            "Batch recipe components only support ingredient or batch references."
        )
    return normalized


def units_are_compatible(candidate_unit: str | None, source_unit: str | None) -> bool:
    if not candidate_unit or not source_unit:
        return True

    normalized_candidate = normalize_unit(candidate_unit)
    normalized_source = normalize_unit(source_unit)

    if normalized_candidate == normalized_source:
        return True

    for from_unit, to_unit in (
        (normalized_candidate, normalized_source),
        (normalized_source, normalized_candidate),
    ):
        try:
            convert_unit(1, from_unit, to_unit)
            return True
        except ValueError:
            continue

    return False

async def active_reference_unit(kind, reference_id, *, ingredients, batches, recipes=None):
    repository = ingredients if kind == "ingredient" else batches if kind == "batch" else recipes
    label = {"ingredient": "Ingredient", "batch": "Batch recipe", "recipe": "Recipe"}[kind]
    item = await repository.get_by_id(reference_id, for_update=True)
    if not item:
        raise ValueError(f"{label} reference {reference_id} not found.")
    if getattr(item, "is_active", True) is False:
        raise ValueError(f"{label} reference {reference_id} is archived and cannot be reused.")
    return getattr(item, "unit" if kind == "ingredient" else "yield_unit", None) if kind != "recipe" else None


async def reference_creates_cycle(current_id, referenced_id, reader, edge_type, visited=None):
    if current_id == referenced_id:
        return True
    visited = set() if visited is None else visited
    if referenced_id in visited:
        return False
    visited.add(referenced_id)
    for component in await reader(referenced_id, for_update=True):
        if normalize_component_type(component.ingredient_type) == edge_type:
            if await reference_creates_cycle(current_id, int(component.reference_id), reader, edge_type, visited):
                return True
    return False


def validate_quantity(value, *, positive=False):
    try:
        quantity = Decimal(str(value))
    except (InvalidOperation, TypeError, ValueError) as error:
        raise ValueError("Quantity must be a valid number") from error
    if not quantity.is_finite() or quantity < 0 or (positive and quantity == 0):
        raise ValueError("Quantity must be finite and " + ("positive" if positive else "nonnegative"))
    return quantity
