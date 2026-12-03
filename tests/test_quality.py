import unittest

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.db import Base
from app.main import data_quality
from app.models import City


class DataQualityEndpointTests(unittest.TestCase):
    def setUp(self):
        self.engine = create_engine(
            "sqlite://",
            connect_args={"check_same_thread": False},
            poolclass=StaticPool,
        )
        Base.metadata.create_all(self.engine)
        self.session = sessionmaker(bind=self.engine)()

    def tearDown(self):
        self.session.close()
        self.engine.dispose()

    def test_reports_source_coverage_and_invalid_commune_codes(self):
        self.session.add_all([
            City(insee_code="59360", name="Loos", population=22000,
                 vacancy_rate=8.5, data_quality="B"),
            City(insee_code="2A004", name="Ajaccio", population=70000,
                 gross_yield=6.2, data_quality="C"),
            City(insee_code="BAD", name="Code invalide", data_quality="D"),
        ])
        self.session.commit()

        result = data_quality(self.session)

        self.assertEqual(result["communes_in_database"], 3)
        self.assertEqual(result["valid_insee_codes"], 2)
        self.assertEqual(result["invalid_insee_codes"], 1)
        self.assertEqual(result["invalid_code_examples"], ["BAD"])
        self.assertEqual(result["sources"]["INSEE"]["communes_covered"], 1)
        self.assertEqual(result["sources"]["LOVAC"]["communes_covered"], 1)
        self.assertEqual(result["sources"]["TERRALYSE"]["communes_covered"], 1)
        self.assertEqual(result["quality_distribution"], {"A": 0, "B": 1, "C": 1, "D": 1})


if __name__ == "__main__":
    unittest.main()
