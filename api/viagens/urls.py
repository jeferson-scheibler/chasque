from django.urls import path

from . import views

urlpatterns = [
    path("viagens/", views.ViagensView.as_view()),
    path("viagens/cidades/", views.CidadesProximasView.as_view()),
    path("viagens/<int:pk>/", views.ViagemView.as_view()),
    path("viagens/<int:pk>/baralho/", views.BaralhoView.as_view()),
    path("viagens/<int:pk>/escolhas/", views.EscolhasView.as_view()),
    path("viagens/<int:pk>/escolhas/<int:lugar_id>/", views.EscolhaView.as_view()),
    path("viagens/<int:pk>/roteiro/", views.RoteiroDaViagemView.as_view()),
]
