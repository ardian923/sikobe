from django import forms
from .models import AIConfiguration

MODELS = {'openai':['gpt-4o-mini'], 'gemini':['gemini-2.0-flash'], 'anthropic':['claude-3-5-haiku-latest'], 'classai':['deepseek-v4.1-flash','glm-5.3-flash','minimax-m2.7','qwen3.7-plus','claude-sonnet-5.5','claude-sonnet-5','claude-sonnet-4.6']}
class AIConfigurationForm(forms.ModelForm):
    provider=forms.ChoiceField(label='Penyedia',choices=[('openai','OpenAI'),('gemini','Gemini'),('anthropic','Claude'),('classai','Classai Router')])
    model=forms.ChoiceField(label='Model', choices=[(v,v) for models in MODELS.values() for v in models])
    api_key=forms.CharField(label='API key',required=False,strip=False,widget=forms.PasswordInput(render_value=False,attrs={'autocomplete':'new-password'}),help_text='Kosongkan untuk mempertahankan kunci yang sudah tersimpan.')
    class Meta:
        model=AIConfiguration
        fields=['provider','model']
    def clean(self):
        data=super().clean()
        if not data.get('api_key') and not self.instance.encrypted_api_key:self.add_error('api_key','Masukkan API key.')
        if data.get('provider') and data.get('model') not in MODELS.get(data['provider'],[]):self.add_error('model','Model tidak sesuai penyedia.')
        if self.instance.pk and self.instance.provider != AIConfiguration.objects.get(pk=self.instance.pk).provider and not data.get('api_key'):
            self.add_error('api_key','Masukkan API key baru saat mengganti penyedia.')
        return data
