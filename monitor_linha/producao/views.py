# views.py
from django.shortcuts import render
from django.http import JsonResponse, HttpResponse
from django.views.decorators.csrf import csrf_exempt
from django.template.loader import render_to_string
from .models import ParadasLinha, MotivosParadas
import csv
from datetime import datetime, timedelta


def tabela_paradas(request):
    """Renderiza a página completa ou apenas a tabela (AJAX)."""
    paradas = ParadasLinha.objects.all().order_by("-inicio_parada")

    # AJAX → retorna só a tabela
    if request.headers.get('x-requested-with') == 'XMLHttpRequest':
        html = render_to_string('producao/tabela_paradas.html', {'paradas': paradas}, request=request)
        return HttpResponse(html)

    # Requisição normal → retorna a página completa
    return render(request, 'producao/paradas.html', {'paradas': paradas})



@csrf_exempt
def registrar_motivo(request):
    """Move uma parada de ParadasLinha para MotivosParadas, sem duplicar."""
    if request.method == "POST":
        nome_linha = (request.POST.get("nome_linha") or "").strip()
        inicio_parada = (request.POST.get("inicio_parada") or "").strip()
        fim_parada = request.POST.get("fim_parada")
        motivo = (request.POST.get("motivo") or "").strip()

        # Normaliza valor do fim_parada
        fim_parada_db = None if fim_parada in ["None", "", None] else fim_parada.strip()

        # Evita duplicação
        if MotivosParadas.objects.filter(
            nome_linha=nome_linha,
            inicio_parada=inicio_parada,
            fim_parada=fim_parada_db
        ).exists():
            return JsonResponse({"status": "duplicado"})

        # Cria novo registro
        MotivosParadas.objects.create(
            nome_linha=nome_linha,
            inicio_parada=inicio_parada,
            fim_parada=fim_parada_db,
            motivo=motivo,
        )

        # Remove o registro original
        ParadasLinha.objects.filter(
            nome_linha=nome_linha,
            inicio_parada=inicio_parada
        ).delete()

        return JsonResponse({"status": "ok"})

    return JsonResponse({"status": "erro"}, status=400)


def exportar_csv(request, filtro):
    """Exporta os registros de MotivosParadas filtrados por período."""
    hoje = datetime.now()

    if filtro == "7dias":
        inicio = hoje - timedelta(days=7)
    elif filtro == "1mes":
        inicio = hoje - timedelta(days=30)
    elif filtro == "6meses":
        inicio = hoje - timedelta(days=180)
    elif filtro == "1ano":
        inicio = hoje - timedelta(days=365)
    else:
        inicio = None

    def parse_datetime(dt_str):
        try:
            return datetime.strptime(dt_str, "%Y-%m-%d %H:%M:%S")
        except Exception:
            return None

    registros = MotivosParadas.objects.all()

    if inicio:
        registros = [
            r for r in registros
            if parse_datetime(str(r.inicio_parada)) and parse_datetime(str(r.inicio_parada)) >= inicio
        ]

    response = HttpResponse(content_type='text/csv; charset=utf-8')
    response['Content-Disposition'] = f'attachment; filename="motivos_paradas_{filtro}.csv"'

    writer = csv.writer(response, delimiter=';', quotechar='"', quoting=csv.QUOTE_MINIMAL)
    writer.writerow(["ID", "Nome da Linha", "Inicio da Parada", "Fim da Parada", "Motivo"])

    for r in registros:
        writer.writerow([
            r.id,
            str(r.nome_linha),
            str(r.inicio_parada),
            str(r.fim_parada) if r.fim_parada else "",
            str(r.motivo)
        ])

    return response

def fechar_paradas_abertas(nome_linha, inicio_nova_parada):
    """
    Fecha automaticamente qualquer parada anterior sem fim,
    marcando como 'Erro de rede'.
    """

    paradas_abertas = ParadasLinha.objects.filter(
        nome_linha=nome_linha,
        fim_parada__isnull=True
    )

    for parada in paradas_abertas:
        # Evita fechar a própria parada se o horário for igual
        if parada.inicio_parada == inicio_nova_parada:
            continue

        MotivosParadas.objects.create(
            nome_linha=parada.nome_linha,
            inicio_parada=parada.inicio_parada,
            fim_parada=inicio_nova_parada,
            motivo="Erro de rede"
        )

        parada.delete()
