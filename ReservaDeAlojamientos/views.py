import uuid
from django.shortcuts import render, get_object_or_404, redirect
from django.contrib.auth.decorators import login_required
from django.contrib import messages
from django.db import transaction
from django.db.models import Q
from django.utils import timezone
from datetime import timedelta
from .models import Reserva, TransaccionPago, Mensaje, Resena, Notificacion

# ==============================================================================
# UTILIDAD INTERNA PARA EL EQUIPO: CREAR NOTIFICACIÓN (RF-20)
# ==============================================================================
def crear_notificacion(usuario, titulo, mensaje, enlace=''):
    """Función reutilizable para que todo el equipo envíe avisos en la app"""
    Notificacion.objects.create(
        usuario=usuario,
        titulo=titulo,
        mensaje=mensaje,
        enlace=enlace
    )

# ==============================================================================
# RF-20: CENTRO DE NOTIFICACIONES
# ==============================================================================
@login_required
def lista_notificaciones(request):
    notificaciones = request.user.notificaciones.all()
    no_leidas = notificaciones.filter(leida=False).count()
    return render(request, 'arreglar_colocar_nombre_notificaciones.html', {
        'notificaciones': notificaciones,
        'no_leidas': no_leidas
    })

@login_required
def marcar_notificacion_leida(request, notificacion_id):
    notificacion = get_object_or_404(Notificacion, id=notificacion_id, usuario=request.user)
    notificacion.leida = True
    notificacion.save()
    if notificacion.enlace:
        return redirect(notificacion.enlace)
    return redirect('lista_notificaciones')

# ==============================================================================
# RF-16: PROCESAMIENTO DE PAGOS (COBRO, RETENCIÓN Y LIBERACIÓN)
# ==============================================================================
@login_required
def procesar_pago(request, codigo_reserva):
    reserva = get_object_or_404(Reserva, codigo_reserva=codigo_reserva, huesped=request.user)

    if reserva.estado != 'PENDIENTE_PAGO':
        messages.warning(request, 'Esta reserva no está pendiente de pago.')
        return redirect('historial_pagos')

    if request.method == 'POST':
        metodo_pago = request.POST.get('metodo_pago', 'Tarjeta Crédito/Débito')
        simular_rechazo = request.POST.get('simular_rechazo') == 'on'  # Útil para probar excepción E1 en la sustentación
        codigo_comprobante = f"CMP-{uuid.uuid4().hex[:10].upper()}"

        with transaction.atomic():
            if simular_rechazo:
                TransaccionPago.objects.create(
                    reserva=reserva,
                    numero_comprobante=codigo_comprobante,
                    metodo_pago=metodo_pago,
                    monto=reserva.total_pagar,
                    estado='FALLIDO'
                )
                messages.error(request, 'Pago rechazado por la pasarela. Intenta con otro método.')
                return redirect('procesar_pago', codigo_reserva=reserva.codigo_reserva)

            # 1. Cobrar y retener fondos hasta el check-in
            TransaccionPago.objects.create(
                reserva=reserva,
                numero_comprobante=codigo_comprobante,
                metodo_pago=metodo_pago,
                monto=reserva.total_pagar,
                estado='RETENIDO'
            )

            # 2. Confirmar la reserva
            reserva.estado = 'CONFIRMADA'
            reserva.save()

            # 3. Notificar a huésped y anfitrión (RF-20)
            crear_notificacion(
                usuario=request.user,
                titulo='Pago aprobado y reserva confirmada',
                mensaje=f'Tu pago por ${reserva.total_pagar} fue exitoso. Comprobante: {codigo_comprobante}.',
                enlace=f'/comprobante/{codigo_comprobante}/'
            )
            crear_notificacion(
                usuario=reserva.alojamiento.anfitrion,
                titulo='Nueva reserva confirmada',
                mensaje=f'{request.user.username} confirmó su reserva en {reserva.alojamiento.titulo}. Fondos retenidos hasta check-in.',
                enlace=f'/chat/{reserva.codigo_reserva}/'
            )

        messages.success(request, f'¡Pago exitoso! Comprobante generado: {codigo_comprobante}')
        return redirect('ver_comprobante', numero_comprobante=codigo_comprobante)

    return render(request, 'arreglar_colocar_nombre_checkout_pago.html', {'reserva': reserva})

@login_required
def liberar_fondos_anfitrion(request, transaccion_id):
    """CU-17 (Flujo alterno A2): Libera los fondos retenidos al anfitrión tras el check-in"""
    transaccion = get_object_or_404(TransaccionPago, id=transaccion_id)
    anfitrion = transaccion.reserva.alojamiento.anfitrion

    if request.user != anfitrion and not request.user.is_staff:
        messages.error(request, 'No tienes permiso para liberar estos fondos.')
        return redirect('historial_pagos')

    if transaccion.estado == 'RETENIDO':
        transaccion.estado = 'LIBERADO'
        transaccion.save()

        crear_notificacion(
            usuario=anfitrion,
            titulo='Fondos liberados a tu cuenta',
            mensaje=f'Se han liberado ${transaccion.monto} de la reserva {str(transaccion.reserva.codigo_reserva)[:8]}.',
            enlace=f'/comprobante/{transaccion.numero_comprobante}/'
        )
        messages.success(request, 'Fondos liberados exitosamente al anfitrión.')

    return redirect('historial_pagos')

# ==============================================================================
# RF-17: HISTORIAL DE TRANSACCIONES Y COMPROBANTES
# ==============================================================================
@login_required
def historial_pagos(request):
    # Muestra transacciones donde el usuario sea huésped O anfitrión
    transacciones = TransaccionPago.objects.filter(
        Q(reserva__huesped=request.user) | Q(reserva__alojamiento__anfitrion=request.user)
    ).select_related('reserva', 'reserva__alojamiento').order_by('-fecha_transaccion')

    estado_filtro = request.GET.get('estado')
    if estado_filtro:
        transacciones = transacciones.filter(estado=estado_filtro)

    return render(request, 'arreglar_colocar_nombre_historial_pagos.html', {
        'transacciones': transacciones,
        'estado_filtro': estado_filtro
    })

@login_required
def ver_comprobante(request, numero_comprobante):
    transaccion = get_object_or_404(TransaccionPago, numero_comprobante=numero_comprobante)
    reserva = transaccion.reserva

    # Seguridad: solo el huésped o el anfitrión de esa reserva pueden ver el recibo
    if request.user != reserva.huesped and request.user != reserva.alojamiento.anfitrion:
        messages.error(request, 'No tienes acceso a este comprobante.')
        return redirect('historial_pagos')

    return render(request, 'arreglar_colocar_nombre_comprobante.html', {
        'transaccion': transaccion,
        'reserva': reserva
    })

# ==============================================================================
# RF-18: MENSAJERÍA INTERNA (CHAT VINCULADO A RESERVA)
# ==============================================================================
@login_required
def chat_reserva(request, codigo_reserva):
    reserva = get_object_or_404(Reserva, codigo_reserva=codigo_reserva)
    anfitrion = reserva.alojamiento.anfitrion
    huesped = reserva.huesped

    if request.user != huesped and request.user != anfitrion:
        messages.error(request, 'No participas en esta reserva.')
        return redirect('lista_notificaciones')

    destinatario = anfitrion if request.user == huesped else huesped

    # Marcar como leídos los mensajes recibidos
    Mensaje.objects.filter(reserva=reserva, destinatario=request.user, leido=False).update(leido=True)

    if request.method == 'POST':
        contenido = request.POST.get('contenido', '').strip()
        if contenido:
            Mensaje.objects.create(
                reserva=reserva,
                alojamiento=reserva.alojamiento,
                remitente=request.user,
                destinatario=destinatario,
                contenido=contenido
            )
            crear_notificacion(
                usuario=destinatario,
                titulo=f'Nuevo mensaje de {request.user.username}',
                mensaje=contenido[:80],
                enlace=f'/chat/{reserva.codigo_reserva}/'
            )
            return redirect('chat_reserva', codigo_reserva=reserva.codigo_reserva)
        else:
            messages.warning(request, 'No puedes enviar un mensaje vacío.')

    mensajes_chat = reserva.mensajes.all()
    return render(request, 'arreglar_colocar_nombre_chat.html', {
        'reserva': reserva,
        'mensajes_chat': mensajes_chat,
        'destinatario': destinatario
    })

# ==============================================================================
# RF-19: SISTEMA DE RESEÑAS Y PUBLICACIÓN EQUILIBRADA
# ==============================================================================
@login_required
def publicar_resena(request, codigo_reserva):
    reserva = get_object_or_404(Reserva, codigo_reserva=codigo_reserva)
    anfitrion = reserva.alojamiento.anfitrion
    huesped = reserva.huesped

    if request.user != huesped and request.user != anfitrion:
        messages.error(request, 'No tienes permiso para reseñar esta reserva.')
        return redirect('historial_pagos')

    if reserva.estado != 'FINALIZADA':
        messages.warning(request, 'Solo puedes dejar reseñas cuando la estadía haya finalizado.')
        return redirect('historial_pagos')

    # Validar plazo máximo (ej. 14 días tras el checkout - CU-10 A1)
    if timezone.now().date() > reserva.fecha_checkout + timedelta(days=14):
        messages.error(request, 'El plazo para publicar una reseña en esta reserva ha vencido.')
        return redirect('historial_pagos')

