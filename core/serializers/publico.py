from rest_framework import serializers

from ..models import CategoriaServico, ConfiguracaoSistema, Servico


class CategoriaResumoSerializer(serializers.ModelSerializer):
    class Meta:
        model = CategoriaServico
        fields = ("id", "nome", "slug", "ordem_exibicao")


class ServicoSerializer(serializers.ModelSerializer):
    categoria = CategoriaResumoSerializer(read_only=True)
    imagem_url = serializers.SerializerMethodField()

    class Meta:
        model = Servico
        fields = (
            "id",
            "nome",
            "slug",
            "categoria",
            "preco",
            "duracao_minutos",
            "descricao",
            "imagem_url",
        )

    def get_imagem_url(self, obj):
        if not obj.imagem:
            return None
        request = self.context.get("request")
        if request:
            return request.build_absolute_uri(obj.imagem.url)
        return obj.imagem.url


class PerfilProfissionalSerializer(serializers.ModelSerializer):
    whatsapp_link = serializers.CharField(
        source="link_whatsapp",
        read_only=True,
    )
    foto_url = serializers.SerializerMethodField()

    class Meta:
        model = ConfiguracaoSistema
        fields = (
            "nome_profissional",
            "foto_url",
            "biografia",
            "instagram_arroba",
            "instagram_url",
            "whatsapp_contato",
            "whatsapp_link",
            "endereco",
            "google_maps_url",
        )

    def get_foto_url(self, obj):
        if not obj.foto:
            return None
        request = self.context.get("request")
        if request:
            return request.build_absolute_uri(obj.foto.url)
        return obj.foto.url