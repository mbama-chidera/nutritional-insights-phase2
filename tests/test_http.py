import json
import sys
import unittest
from pathlib import Path
from unittest.mock import Mock, patch
import azure.functions as func

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'backend'))
import function_app


class HttpTests(unittest.TestCase):
    def request(self,**params):
        return func.HttpRequest(method='GET',url='https://example.azurewebsites.net/api/insights',body=b'',params=params)

    def test_cloud_download_response_and_metadata(self):
        service=Mock()
        service.get_blob_client.return_value.download_blob.return_value.readall.return_value=(ROOT/'phase1/All_Diets.csv').read_bytes()
        with patch.object(function_app,'storage',return_value=service):
            response=function_app.insights(self.request(diet='keto'))
        result=json.loads(response.get_body())
        self.assertEqual(response.status_code,200)
        self.assertEqual(result['summary']['matching_recipes'],1512)
        self.assertEqual(result['metadata']['source'],'Azure Blob Storage')
        self.assertGreater(result['metadata']['execution_ms'],0)
        self.assertNotIn('connection_string',response.get_body().decode())
        service.get_blob_client.assert_called_once_with('datasets','All_Diets.csv')

    def test_invalid_parameters_rejected_before_download(self):
        for params in [{'page':'no'},{'page':'0'},{'page_size':'51'},{'search':'a'*101}]:
            with patch.object(function_app,'storage') as client:
                self.assertEqual(function_app.insights(self.request(**params)).status_code,400)
                client.assert_not_called()

    def test_storage_failure_is_sanitized(self):
        with patch.object(function_app,'storage',side_effect=RuntimeError('secret-test-value')):
            response=function_app.insights(self.request())
        self.assertEqual(response.status_code,503)
        self.assertNotIn('secret-test-value',response.get_body().decode())
        self.assertIn('request_id',json.loads(response.get_body()))


if __name__=='__main__':unittest.main()
