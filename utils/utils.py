from typing import Any


def group_by(key, data):
    result = {}
    for val in data:
        if key in val:
            result.setdefault(val[key], []).append(val)
        else:
            result.setdefault("", []).append(val)
    return result


def group_labs(data):
    result = []
    labs = group_by("Rol", data)
    for row in labs:
        temp = {
            "Rol": labs[row][0]["Rol"],
            "Codigorol": labs[row][0]["Codigorol"],
            "Lugares": labs[row]
        }
        result.append(temp)
    return result


def force_strings(data: Any) -> Any:
    if isinstance(data, (int, float)):
        return str(data)
    elif isinstance(data, bool):
        return str(data).lower()
    elif isinstance(data, dict):
        return {key: force_strings(value) for key, value in data.items()}
    elif isinstance(data, list):
        return [force_strings(item) for item in data]
    else:
        return data
