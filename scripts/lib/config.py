"""Classes and rules of data/config/teacher.yaml."""
import lessons as L

RULES = L.MAIN_TEACHER   # rules; the classes: L.TEACHER (of the track with ATA_TRACK)


def teacher_config():
    """(class -> {group, mriia_epy_id, mriia_class_id, students}, rules) from teacher.yaml: the classes of the
    current lessons (main or the ATA_TRACK track), the rules of the main file."""
    classes = {c: {k: v for k, v in row.items() if k not in ("class", "line")}
               for c, row in L.read_teacher(L.TEACHER)["classes"].items()}
    return classes, L.read_teacher(RULES)["sections"].get("rules", {})
