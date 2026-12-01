"""Business validation shared by all persistence entry points, independent of Qt."""
from aion_checklist.domain.activities import ACTIVITIES, BY_ID, FieldKind, Scope
from aion_checklist.domain.models import CLASSES


class ValidationError(ValueError):
    def __init__(self, key, **values):
        self.key = key
        self.values = values
        super().__init__(key)


def field_definition(field_id):
    activity = BY_ID.get(field_id.removesuffix(".done"))
    if activity is None or activity.kind == FieldKind.GROUP:
        raise ValidationError("unknown_field")
    if field_id.endswith(".done") and activity.kind not in (FieldKind.DURATION_CHECK, FieldKind.INTEGER_CHECK):
        raise ValidationError("unknown_field")
    return activity


def is_boolean(field_id):
    return field_id.endswith(".done") or field_definition(field_id).kind == FieldKind.CHECK


def validate_value(field_id, value, *, allow_uninitialized=False):
    activity = field_definition(field_id)
    if is_boolean(field_id):
        if type(value) is not bool:
            raise ValidationError("checkbox_error")
    elif value is None and allow_uninitialized and activity.initial_required:
        return
    elif type(value) is not int or not activity.minimum <= value <= activity.maximum:
        if activity.kind == FieldKind.DURATION_CHECK:
            raise ValidationError("duration_error")
        raise ValidationError("integer_error", minimum=activity.minimum, maximum=activity.maximum)


def validate_character(class_name, custom_name):
    if class_name not in CLASSES:
        raise ValidationError("class_error")
    if not isinstance(custom_name, str) or any(ord(char) < 32 or ord(char) == 127 for char in custom_name):
        raise ValidationError("name_error")
    return custom_name.strip()


def default_values(scope=Scope.CHARACTER):
    values = {}
    for activity in ACTIVITIES:
        if activity.kind == FieldKind.GROUP or activity.scope != scope:
            continue
        if activity.kind == FieldKind.CHECK:
            values[activity.id] = False
        elif activity.initial_required:
            values[activity.id] = None
        else:
            values[activity.id] = activity.maximum if activity.kind == FieldKind.DURATION_CHECK else activity.initial_value
        if activity.kind in (FieldKind.DURATION_CHECK, FieldKind.INTEGER_CHECK):
            values[activity.id + ".done"] = False
    return values
