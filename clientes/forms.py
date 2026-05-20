from django import forms

from .models import Cliente, ColaboradorTask, FestaInfo, FornecedorTask, MaterialTask


class ClienteForm(forms.ModelForm):
    data_festa = forms.DateField(
        widget=forms.DateInput(attrs={'type': 'date'}),
        input_formats=['%Y-%m-%d'],
    )
    hora_festa = forms.TimeField(
        widget=forms.TimeInput(attrs={'type': 'time'}),
        input_formats=['%H:%M'],
    )

    class Meta:
        model = Cliente
        fields = [
            'nome_completo',
            'cpf',
            'cep',
            'endereco',
            'numero_residencia',
            'complemento',
            'tipo_evento',
            'data_festa',
            'hora_festa',
        ]
        widgets = {
            'cpf': forms.TextInput(attrs={'maxlength': 11, 'minlength': 11, 'inputmode': 'numeric'}),
            'cep': forms.TextInput(attrs={'maxlength': 8, 'minlength': 8, 'inputmode': 'numeric'}),
        }


class FestaInfoForm(forms.ModelForm):
    class Meta:
        model = FestaInfo
        fields = ['valor_total_contrato']
        widgets = {
            'valor_total_contrato': forms.NumberInput(attrs={'step': '0.01', 'min': '0'}),
        }


class FornecedorTaskForm(forms.ModelForm):
    class Meta:
        model = FornecedorTask
        fields = ['nome_fornecedor', 'valor', 'pago']
        widgets = {
            'valor': forms.NumberInput(attrs={'step': '0.01', 'min': '0'}),
        }


class MaterialTaskForm(forms.ModelForm):
    valor_aluguel = forms.DecimalField(required=False, min_value=0, decimal_places=2, max_digits=10)

    class Meta:
        model = MaterialTask
        fields = ['nome_item', 'valor_aluguel', 'data_devolucao', 'hora_devolucao']
        widgets = {
            'valor_aluguel': forms.NumberInput(attrs={'step': '0.01', 'min': '0'}),
            'data_devolucao': forms.DateInput(attrs={'type': 'date'}),
            'hora_devolucao': forms.TimeInput(attrs={'type': 'time'}),
        }

    def clean_valor_aluguel(self):
        return self.cleaned_data.get('valor_aluguel') or 0


class ColaboradorTaskForm(forms.ModelForm):
    class Meta:
        model = ColaboradorTask
        fields = ['nome_colaborador', 'valor', 'pago']
        widgets = {
            'valor': forms.NumberInput(attrs={'step': '0.01', 'min': '0'}),
        }
