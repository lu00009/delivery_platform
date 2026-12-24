from app.core.errors import Conflict, NotFound, ValidationFailed


class CategoryNotFound(NotFound):
    default_code = "CATEGORY_NOT_FOUND"
    default_message = "Category not found."


class CategorySlugTaken(Conflict):
    default_code = "CATEGORY_SLUG_TAKEN"
    default_message = "Another category already uses this slug."


class InvalidParentCategory(ValidationFailed):
    default_code = "INVALID_PARENT_CATEGORY"
    default_message = "The parent category is not valid for this category."


class CategoryInUse(Conflict):
    default_code = "CATEGORY_IN_USE"
    default_message = "The category still has subcategories or products."


class CategoryIconRequired(ValidationFailed):
    default_code = "CATEGORY_ICON_REQUIRED"
    default_message = "An active category needs an icon."


class SectionNotFound(NotFound):
    # Also the answer for another merchant's section.
    default_code = "SECTION_NOT_FOUND"
    default_message = "Menu section not found."


class SectionNotEmpty(Conflict):
    default_code = "SECTION_NOT_EMPTY"
    default_message = "Move or delete the section's products first."


class ProductNotFound(NotFound):
    # Also the answer for another merchant's product.
    default_code = "PRODUCT_NOT_FOUND"
    default_message = "Product not found."


class InvalidPlatformCategory(ValidationFailed):
    default_code = "INVALID_PLATFORM_CATEGORY"
    default_message = "The category does not exist, is inactive or is for another kind of merchant."


class OptionGroupNotFound(NotFound):
    default_code = "OPTION_GROUP_NOT_FOUND"
    default_message = "Option group not found."


class OptionNotFound(NotFound):
    default_code = "OPTION_NOT_FOUND"
    default_message = "Option not found."


class InvalidSelectionRange(ValidationFailed):
    default_code = "INVALID_SELECTION_RANGE"
    default_message = (
        "min_select must not exceed max_select, and required must be true exactly "
        "when min_select is at least 1."
    )


class CategoryReorderMismatch(ValidationFailed):
    # details: expected_ids (the siblings to order, each exactly once)
    default_code = "CATEGORY_REORDER_MISMATCH"
    default_message = "List every category under this parent exactly once."


class ProductImportInvalid(ValidationFailed):
    # details: rows: [{"row": index in rows (0-based), "field": str, "code": str}]
    # codes: invalid_platform_category, duplicate_in_file, product_exists
    default_code = "PRODUCT_IMPORT_INVALID"
    default_message = "Some rows are invalid; nothing was imported."
