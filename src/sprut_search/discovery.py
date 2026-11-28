"""Subject-specific, manually opened resources. A suggestion never counts as coverage."""
import re

EDUCATION = re.compile(r"\b(?:tutor\w*|school\w*|classroom\w*|teacher\w*|pedagog\w*|"
                       r"educati\w*|homework|phonics|literacy|"
                       r"репетитор\w*|школь\w*|учител\w*|педагог\w*|ученик\w*|"
                       r"образовани\w*|обучени\w*\s+(?:дет\w*|чтени\w*|школьник\w*))\b", re.I)

MANUAL = (
    (re.compile(r"\b(?:machine learning|classification|benchmark datasets?|openml|"
                r"машинн\w+ обучени\w*|классификаци\w*|бенчмарк\w*)\b", re.I),
     dict(name="OpenML", url="https://www.openml.org/search?type=data",
          purpose="Наборы данных, версии и задачи машинного обучения")),
    (re.compile(r"\b(?:earthquakes?|seismic\w*|seismolog\w*|землетрясени\w*|сейсм\w*)\b", re.I),
     dict(name="USGS Earthquake Catalog", url="https://earthquake.usgs.gov/earthquakes/search/",
          purpose="Зарегистрированные землетрясения, время, магнитуда и карточки событий")),
)


def suggestions(text=None):
    return [dict(item, mode="manual", called=False) for pattern, item in MANUAL
            if text is None or pattern.search(text)]
