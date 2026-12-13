from unittest import TestCase
from unittest.mock import patch
from io import BytesIO
import json
from obe.services import ai_provider as a

class MockResponse(BytesIO):
    def __enter__(self): return self
    def __exit__(self,*args): self.close()

class TestProviders(TestCase):
    def test_semua_provider_dan_kebocoran_data(self):
        out={'openai':{'choices':[{'finish_reason':'stop','message':{'content':'Deskripsi'}}]},'gemini':{'candidates':[{'finishReason':'STOP','content':{'parts':[{'text':'Deskripsi'}]}}]},'anthropic':{'stop_reason':'end_turn','content':[{'type':'text','text':'Deskripsi'}]}}
        out['classai'] = out['openai']
        for provider,result in out.items():
            with self.subTest(provider=provider),patch('obe.services.ai_provider.urlopen',return_value=MockResponse(json.dumps(result).encode())) as u:
                data={'nama':'MK','kode':'MK','sks':3,'deskripsi':'rahasia deskripsi','nim':'rahasia nim'}
                self.assertEqual(a.buat_deskripsi(provider,'model',data,[{'kode':'C1','deskripsi':'CPL'}],config={provider:{'api_key':'secret','models':['model']}}),'Deskripsi')
                body=u.call_args.args[0].data.decode();self.assertNotIn('rahasia nim',body);self.assertNotIn('rahasia deskripsi',body);self.assertNotIn('"sks"',body);self.assertNotIn('secret',body)
    def test_pesan_error_aman(self):
        with patch('obe.services.ai_provider.urlopen',side_effect=RuntimeError('secret exception')):
            with self.assertRaises(a.AIProviderError) as err:a.buat_deskripsi('openai','model',{'nama':'MK'},[],config={'openai':{'api_key':'secret','models':['model']}})
            self.assertNotIn('secret',str(err.exception))

    def test_classai_endpoint_and_json_mode(self):
        result = {'choices': [{'finish_reason': 'stop', 'message': {'content': '{}'}}]}
        with patch('obe.services.ai_provider.urlopen', return_value=MockResponse(json.dumps(result).encode())) as mock:
            self.assertEqual(a._call('classai', 'deepseek-v4.1-flash', 'secret', 'prompt', {}, json_mode=True), '{}')
            req = mock.call_args.args[0]
            self.assertEqual(req.full_url, 'https://router.classai.id/v1/chat/completions')
            self.assertEqual(req.get_header('Authorization'), 'Bearer secret')
            self.assertEqual(json.loads(req.data)['response_format'], {'type': 'json_object'})
