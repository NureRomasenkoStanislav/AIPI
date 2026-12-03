# ruff: noqa
"""
Детерміноване середовище предметної області «Прийоми рефакторингу» (варіант 12).
Джерела перевірених фактів:
1. Fowler, M. Refactoring: Improving the Design of Existing Code, 2nd Edition. Addison-Wesley, 2018.
2. Refactoring Catalog (https://refactoring.com/catalog/).
"""

from __future__ import annotations

REFACTORING_CATALOG: dict[str, dict[str, str]] = {
    "extract_method": {
        "name": "Extract Method (Extract Function)",
        "category": "Composing Methods",
        "problem": "Фрагмент коду всередині довгого методу можна згрупувати разом і пояснити окремою назвою.",
        "mechanics": "Створити новий метод із назвою, що розкриває намір коду, перенести туди виділений фрагмент і передати локальні змінні як параметри.",
        "inverse": "inline_method",
    },
    "inline_method": {
        "name": "Inline Method (Inline Function)",
        "category": "Composing Methods",
        "problem": "Тіло методу є настільки ж зрозумілим і простим, як і його назва, або делегування стало надлишковим.",
        "mechanics": "Замінити кожен виклик методу його тілом у місцях використання та видалити оголошення самого методу.",
        "inverse": "extract_method",
    },
    "move_method": {
        "name": "Move Method (Move Function)",
        "category": "Moving Features",
        "problem": "Метод частіше звертається до полів і методів іншого класу, ніж до класу, у якому він оголошений (запах Feature Envy).",
        "mechanics": "Оголосити метод у цільовому класі, перенести тіло з передачею потрібного контексту та делегувати виклик зі старого класу.",
        "inverse": "move_method",
    },
    "rename_variable": {
        "name": "Rename Variable",
        "category": "Encapsulation / Naming",
        "problem": "Назва змінної не розкриває її призначення у поточному контексті коду.",
        "mechanics": "Перевірити область видимості змінної, змінити її ім'я у місці оголошення та в усіх посиланнях із перевіркою тестами.",
        "inverse": "rename_variable",
    },
    "replace_conditional_with_polymorphism": {
        "name": "Replace Conditional with Polymorphism",
        "category": "Simplifying Conditional Logic",
        "problem": "Умовний оператор (if/else або switch) обирає різну поведінку залежно від типу об'єкта у кількох місцях коду.",
        "mechanics": "Створити ієрархію підкласів або реалізацій інтерфейсу та перенести кожну гілку умови у відповідний перевизначений метод.",
        "inverse": "replace_polymorphism_with_conditional",
    },
    "introduce_parameter_object": {
        "name": "Introduce Parameter Object",
        "category": "Data Clumps / Encapsulation",
        "problem": "Група параметрів постійно передається разом у кілька методів або функцій (запах Data Clumps).",
        "mechanics": "Створити окремий клас або структуру даних (DTO/record) для об'єднання групи параметрів і замінити ними список аргументів.",
        "inverse": "preserve_whole_object_or_inline_class",
    },
    "encapsulate_variable": {
        "name": "Encapsulate Variable",
        "category": "Encapsulation",
        "problem": "Змінна або поле класу має широкий публічний доступ, що ускладнює контроль змін та відстеження залежностей.",
        "mechanics": "Створити функції доступу (getter/setter) для читання та оновлення значення, обмежити область видимості самої змінної.",
        "inverse": "inline_variable",
    },
}


def normalize_key(raw: str) -> str:
    """Нормалізує ідентифікатор прийому рефакторингу (регістр, пробіли, дефіси)."""
    return raw.strip().lower().replace("-", "_").replace(" ", "_")


def lookup_refactoring(technique: str) -> str:
    """Повертає перевірені факти про прийом рефакторингу з каталогу за його ідентифікатором.

    Args:
        technique: Ідентифікатор прийому рефакторингу (наприклад, 'extract_method' або 'move_method').

    Returns:
        Структурований опис прийому рефакторингу або маркер 'NOT_FOUND', якщо об'єкт відсутній у середовищі.
    """
    if not isinstance(technique, str) or not technique.strip():
        return "NOT_FOUND: порожній ідентифікатор прийому рефакторингу."

    key = normalize_key(technique)
    item = REFACTORING_CATALOG.get(key)
    if item is None:
        available = ", ".join(sorted(REFACTORING_CATALOG.keys()))
        return f"NOT_FOUND: прийом '{key}' відсутній у базі знань. Доступні ключі: {available}."

    return (
        f"ID: {key}\n"
        f"Назва: {item['name']}\n"
        f"Категорія: {item['category']}\n"
        f"Проблема (коли застосовувати): {item['problem']}\n"
        f"Механіка виконання: {item['mechanics']}\n"
        f"Зворотний прийом: {item['inverse']}"
    )


def get_inverse_refactoring(technique: str) -> str:
    """Повертає зворотний (протилежний) прийом рефакторингу для вказаного прийому.

    Args:
        technique: Ідентифікатор прийому рефакторингу (наприклад, 'extract_method').

    Returns:
        Інформація про зворотний прийом рефакторингу або маркер 'NOT_FOUND'.
    """
    if not isinstance(technique, str) or not technique.strip():
        return "NOT_FOUND: порожній ідентифікатор прийому рефакторингу."

    key = normalize_key(technique)
    item = REFACTORING_CATALOG.get(key)
    if item is None:
        return f"NOT_FOUND: прийом '{key}' відсутній у базі знань."

    inverse_key = item["inverse"]
    inverse_item = REFACTORING_CATALOG.get(inverse_key)
    if inverse_item is not None:
        return (
            f"Для прийому '{key}' ({item['name']}) зворотним є '{inverse_key}' ({inverse_item['name']}): "
            f"{inverse_item['problem']}"
        )
    return f"Для прийому '{key}' ({item['name']}) зворотним прийомом є '{inverse_key}'."
