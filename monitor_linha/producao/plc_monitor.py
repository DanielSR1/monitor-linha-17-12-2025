import os
import time
import snap7
from snap7.util import get_bool
from datetime import datetime
from asgiref.sync import async_to_sync
from channels.layers import get_channel_layer

# ⚙️ Configurações Django
os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'monitor_linha.settings')

from producao.models import ParadasLinha, MotivosParadas


# --- Configuração do PLC ---
PLC_IP = "192.168.0.1"
RACK = 0
SLOT = 3
DB_NUMBER = 8      # DB a ser lido
BYTE_INDEX = 52    # Byte dentro do DB
BIT_INDEX = 3      # Bit dentro do byte
SLEEP_TIME = 0.5   # tempo entre leituras (segundos)
CONFIRM_READS = 2  # número de leituras consecutivas para confirmar mudança

# Canal WebSocket (para Django Channels)
channel_layer = get_channel_layer()


def notify_frontend(evento, dados):
    """
    Envia uma mensagem ao front-end via Django Channels
    """
    if channel_layer is None:
        return
    try:
        async_to_sync(channel_layer.group_send)(
            "paradas",
            {"type": "send_update", "data": {"evento": evento, **dados}},
        )
    except Exception as e:
        print(f"⚠️ Erro ao notificar frontend: {e}")


def fechar_paradas_abertas(nome_linha, inicio_nova_parada):
    """
    Fecha automaticamente paradas abertas sem fim,
    marcando motivo como 'Erro de rede'
    """
    paradas_abertas = ParadasLinha.objects.filter(
        nome_linha=nome_linha,
        fim_parada__isnull=True
    )

    for parada in paradas_abertas:
        MotivosParadas.objects.create(
            nome_linha=parada.nome_linha,
            inicio_parada=parada.inicio_parada,
            fim_parada=inicio_nova_parada,
            motivo="Erro de rede"
        )
        parada.delete()


def main():
    client = snap7.client.Client()

    while True:
        try:
            if not client.get_connected():
                print(f"🔌 Conectando ao PLC em {PLC_IP}...")
                client.connect(PLC_IP, RACK, SLOT)

                if client.get_connected():
                    print(f"✅ Conectado ao PLC {PLC_IP}")
                    notify_frontend("conectado", {"ip": PLC_IP})
                else:
                    print("❌ Falha na conexão com o PLC.")
                    
                    continue

            # Leitura inicial
            data = client.db_read(DB_NUMBER, BYTE_INDEX, 1)
            last_state = get_bool(data, 0, BIT_INDEX)
            parada_atual = None
            print(f"🔍 Estado inicial: {'RODANDO' if last_state else 'PARADO'}")

            stable_state = last_state
            confirm_count = 0

            while True:
                data = client.db_read(DB_NUMBER, BYTE_INDEX, 1)
                current_state = get_bool(data, 0, BIT_INDEX)

                if current_state == stable_state:
                    confirm_count = 0
                else:
                    confirm_count += 1

                    if confirm_count >= CONFIRM_READS:
                        confirm_count = 0
                        last_state, stable_state = stable_state, current_state

                        # 🔴 Início de parada
                        if last_state is True and current_state is False:
                            inicio = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

                            # ✅ Fecha paradas anteriores abertas
                            fechar_paradas_abertas("slitter", inicio)

                            # ✅ Cria nova parada
                            parada_atual = ParadasLinha.objects.create(
                                nome_linha="slitter",
                                inicio_parada=inicio,
                            )

                            print(f"🔴 Linha PAROU às {inicio}")
                            notify_frontend("inicio_parada", {
                                "linha": "slitter",
                                "inicio": inicio
                            })

                        # 🟢 Fim da parada
                        elif last_state is False and current_state is True and parada_atual:
                            fim = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
                            parada_atual.fim_parada = fim
                            parada_atual.save()

                            print(f"🟢 Linha VOLTOU às {fim}")
                            notify_frontend("fim_parada", {
                                "linha": parada_atual.nome_linha,
                                "fim": fim
                            })

                            parada_atual = None

                        stable_state = current_state

                time.sleep(SLEEP_TIME)

        except Exception as e:
            print(f"⚠️ Erro na leitura do PLC: {e}")
            notify_frontend("erro", {"mensagem": str(e)})
            time.sleep(2)

        finally:
            try:
                client.disconnect()
                print("🔌 Desconectado do PLC. Tentando reconecxão...")
                
            except Exception:
                time.sleep(5)
