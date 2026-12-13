import copy
import json
import unittest
from unittest.mock import patch
from io import BytesIO

from obe.services import ai_provider as ai

MK = {'kode': 'MK1', 'nama': 'Contoh', 'sks': 3, 'nim': 'RAHASIA_NIM', 'nilai': 'RAHASIA_NILAI'}
CPL = [{'kode': 'CPL1', 'deskripsi': 'Mampu', 'nim': 'RAHASIA_NIM'}]
CONFIG = {p: {'api_key': 'KEY_RAHASIA', 'models': ['model-1']} for p in ai.PROVIDERS}
PLAN = {'cpmk': [{'kode': f'CPMK{i}', 'deskripsi': 'Mampu', 'cpl': 'CPL1', 'sub': [
    {'kode': 'S1', 'deskripsi': 'Mampu', 'asesmen': {'tugas': 60, 'uts': 40}}]} for i in range(1, 5)],
    'pertemuan': [{'nomor': i, 'sub': f'CPMK{(i - 1) % 4 + 1}/S1', 'materi': 'Topik', 'asesmen': ['tugas']} for i in range(1, 17)]}

def response(provider, content):
    if provider in ('openai', 'classai'):
        data = {'choices': [{'finish_reason': 'stop', 'message': {'content': content}}]}
    elif provider == 'gemini':
        data = {'candidates': [{'finishReason': 'STOP', 'content': {'parts': [{'text': content}]}}]}
    else:
        data = {'stop_reason': 'end_turn', 'content': [{'type': 'text', 'text': content}]}
    return BytesIO(json.dumps(data).encode())


class ProviderTests(unittest.TestCase):
    def test_all_providers_and_private_fields(self):
        for provider in sorted(ai.PROVIDERS):
            with self.subTest(provider=provider), patch.object(ai, 'urlopen', return_value=response(provider, json.dumps(PLAN))) as mock:
                self.assertEqual(ai.buat_rencana(provider, 'model-1', MK, CPL, config=CONFIG), PLAN)
                req = mock.call_args.args[0]
                body = req.data.decode()
                payload = json.loads(body)
                if provider in ('openai', 'classai'):
                    sent = json.loads(payload['messages'][1]['content'])
                elif provider == 'gemini':
                    sent = json.loads(payload['contents'][0]['parts'][0]['text'])
                else:
                    sent = json.loads(payload['messages'][0]['content'])
                self.assertEqual(set(sent['mata_kuliah']), {'nama', 'sks', 'deskripsi'})
                self.assertNotIn('RAHASIA_NIM', body)
                self.assertNotIn('RAHASIA_NILAI', body)
                self.assertNotIn('KEY_RAHASIA', req.full_url)
                self.assertEqual(mock.call_args.kwargs['timeout'], ai.TIMEOUT)

    def test_cardinality_coverage_and_prompt(self):
        for count in list(range(1, 7)) + [16]:
            cpl = [{'kode': f'CPL{i}', 'deskripsi': 'CPL'} for i in range(1, count + 1)]
            total = max(4, count)
            p = copy.deepcopy(PLAN)
            p['cpmk'] = [copy.deepcopy(PLAN['cpmk'][0]) for _ in range(total)]
            for i, c in enumerate(p['cpmk']):
                c['kode'] = f'CPMK{i+1}'
                c['cpl'] = f'CPL{i % count + 1}'
            for i, meeting in enumerate(p['pertemuan']):
                meeting['sub'] = f'CPMK{i % total + 1}/S1'
            with patch.object(ai, '_call', return_value=json.dumps(p)) as call:
                self.assertEqual(ai.buat_rencana('openai', 'model-1', MK, cpl, config=CONFIG), p)
                prompt = call.call_args.args[3]
                self.assertIn('tepat 4 CPMK', prompt)
                self.assertIn('tepat satu Sub-CPMK', prompt)
                self.assertIn('Semua CPL', prompt)
            variants = []
            q = copy.deepcopy(p); q['cpmk'].pop(); variants.append(q)
            q = copy.deepcopy(p); q['cpmk'].append(copy.deepcopy(q['cpmk'][0])); variants.append(q)
            q = copy.deepcopy(p); q['cpmk'][0]['sub'] = []; variants.append(q)
            q = copy.deepcopy(p); q['cpmk'][0]['sub'].append(copy.deepcopy(q['cpmk'][0]['sub'][0])); variants.append(q)
            if count > 1:
                q = copy.deepcopy(p)
                for c in q['cpmk']:
                    if c['cpl'] == f'CPL{count}': c['cpl'] = 'CPL1'
                variants.append(q)
            for q in variants:
                with self.subTest(count=count, plan=q), patch.object(ai, '_call', return_value=json.dumps(q)):
                    with self.assertRaises(ai.AIProviderError):
                        ai.buat_rencana('openai', 'model-1', MK, cpl, config=CONFIG)
        with self.assertRaises(ai.AIProviderError):
            ai.buat_rencana('openai', 'model-1', MK, [], config=CONFIG)

    def test_more_than_16_cpl_fails_before_provider_call(self):
        cpl = [{'kode': f'CPL{i}', 'deskripsi': 'CPL'} for i in range(1, 18)]
        with patch.object(ai, '_call') as call:
            with self.assertRaisesRegex(ai.AIProviderError, 'lebih dari 16 CPL'):
                ai.buat_rencana('openai', 'model-1', MK, cpl, config=CONFIG)
            call.assert_not_called()

    def test_deskripsi(self):
        with patch.object(ai, 'urlopen', return_value=response('anthropic', 'Deskripsi mata kuliah.')) as mock:
            self.assertEqual(ai.buat_deskripsi('anthropic', 'model-1', {'nama': 'Contoh'}, CPL, config=CONFIG), 'Deskripsi mata kuliah.')
            body = json.loads(mock.call_args.args[0].data)
            sent = json.loads(body['messages'][0]['content'])
            self.assertEqual(sent['mata_kuliah'], {'nama': 'Contoh'})
            self.assertEqual(sent['cpl'], [{'kode': 'CPL1', 'deskripsi': 'Mampu'}])

    def test_allowlist_and_malformed_config(self):
        with patch.object(ai, 'urlopen') as mock:
            for provider, model, config in [('openai', 'bad', CONFIG), ('other', 'model-1', CONFIG), ('openai', 'model-1', {'openai': {'api_key': 'x', 'models': 'model-1'}})]:
                with self.subTest(provider=provider, model=model), self.assertRaises(ai.AIProviderError):
                    ai.buat_deskripsi(provider, model, MK, CPL, config=config)
            mock.assert_not_called()

    def test_safe_error(self):
        with patch.object(ai, 'urlopen', side_effect=RuntimeError('KEY_RAHASIA response body')):
            with self.assertRaises(ai.AIProviderError) as caught:
                ai.buat_deskripsi('openai', 'model-1', MK, CPL, config=CONFIG)
            self.assertNotIn('KEY_RAHASIA', str(caught.exception))
            self.assertTrue(caught.exception.__suppress_context__)

    def test_invalid_plans(self):
        variants = []
        p = copy.deepcopy(PLAN); p['pertemuan'].pop(); variants.append(json.dumps(p))
        p = copy.deepcopy(PLAN); p['pertemuan'][-1]['nomor'] = 17; variants.append(json.dumps(p))
        p = copy.deepcopy(PLAN); p['pertemuan'][0]['sub'] = 'S1'; variants.append(json.dumps(p))
        p = copy.deepcopy(PLAN); p['cpmk'][0]['sub'][0]['asesmen']['tugas'] = 10; variants.append(json.dumps(p))
        p = copy.deepcopy(PLAN); p['cpmk'][0]['cpl'] = 'CPL2'; variants.append(json.dumps(p))
        p = copy.deepcopy(PLAN); p['pertemuan'][0]['asesmen'] = ['uas']; variants.append(json.dumps(p))
        p = copy.deepcopy(PLAN); p['extra'] = 1; variants.append(json.dumps(p))
        variants += ['```json\n{}\n```', '{"cpmk":[],"cpmk":[],"pertemuan":[]}']
        for value in variants:
            with self.subTest(value=value), patch.object(ai, 'urlopen', return_value=response('openai', value)):
                with self.assertRaises(ai.AIProviderError):
                    ai.buat_rencana('openai', 'model-1', MK, CPL, config=CONFIG)

    def test_truncated_provider_response(self):
        bad = BytesIO(json.dumps({'choices': [{'finish_reason': 'length', 'message': {'content': 'partial'}}]}).encode())
        with patch.object(ai, 'urlopen', return_value=bad), self.assertRaises(ai.AIProviderError):
            ai.buat_deskripsi('openai', 'model-1', MK, CPL, config=CONFIG)


if __name__ == '__main__':
    unittest.main()
