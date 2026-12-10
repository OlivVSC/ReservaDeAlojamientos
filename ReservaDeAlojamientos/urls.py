from django.urls import path
from . import views

urlpatterns = [
    path('notificaciones/', views.lista_notificaciones, name='lista_notificaciones'),
    path('notificaciones/leer/<int:notificacion_id>/', views.marcar_notificacion_leida, name='marcar_notificacion_leida'),
    path('pagar/<uuid:codigo_reserva>/', views.procesar_pago, name='procesar_pago'),
    path('liberar-fondos/<int:transaccion_id>/', views.liberar_fondos_anfitrion, name='liberar_fondos'),
    path('historial-pagos/', views.historial_pagos, name='historial_pagos'),
    path('comprobante/<str:numero_comprobante>/', views.ver_comprobante, name='ver_comprobante'),
    path('chat/<uuid:codigo_reserva>/', views.chat_reserva, name='chat_reserva'),
    path('resena/<uuid:codigo_reserva>/', views.publicar_resena, name='publicar_resena'),
]
