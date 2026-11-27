import unittest
import pandas as pd
from src.agents.market import MarketAgent


class ForecastDatesTest(unittest.TestCase):
    def test_horizon_begins_at_harvest_and_never_loads_future_prices(self):
        class Data:
            def get_price_data(self, **kwargs):
                self.years = kwargs['years']
                return pd.DataFrame({'Year': self.years[-3:], 'Value': [100, 110, 120]})
        data = Data()
        agent = MarketAgent('test', data)
        result = agent.act(dict(crop='rice_paddy', country='india', production_year=2023))
        self.assertEqual(max(data.years), 2022)
        dates = [(p['year'], p['month']) for p in result['price_forecast']]
        self.assertEqual((dates[0], dates[-1], len(dates)), ((2023, 10), (2024, 9), 12))
