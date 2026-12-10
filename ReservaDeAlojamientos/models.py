from django.db import models
from django.contrib.auth.models import User
from django.core.validators import MinValueValidator, MaxValueValidator
import uuid


# ==============================================================================
# MÓDULO 1: USUARIOS, ROLES Y VERIFICACIÓN (RF-01 a RF-04)
# ==============================================================================

class PerfilUsuario(models.Model):
    ROLES = [
        ('HUESPED', 'Huésped'),
        ('ANFITRION', 'Anfitrión'),
        ('AMBOS', 'Ambos (Huésped y Anfitrión)'),
    ]
    TIPOS_DOCUMENTO = [
        ('CC', 'Cédula de Ciudadanía'),
        ('CE', 'Cédula de Extranjería'),
        ('PAS', 'Pasaporte'),
    ]

    usuario = models.OneToOneField(User, on_delete=models.CASCADE, related_name='perfil')
    rol_activo = models.CharField(max_length=15, choices=ROLES, default='HUESPED')
    
    # RF-04: Gestión de perfil
    telefono = models.CharField(max_length=20, blank=True, null=True)
    foto_perfil = models.ImageField(upload_to='perfiles/', blank=True, null=True)
    biografia = models.TextField(blank=True, null=True)
    idioma_preferido = models.CharField(max_length=30, default='Español')
    
    # RF-03: Verificación de identidad y contacto
    email_verificado = models.BooleanField(default=False)
    telefono_verificado = models.BooleanField(default=False)
    identidad_verificada = models.BooleanField(default=False)
    tipo_documento = models.CharField(max_length=10, choices=TIPOS_DOCUMENTO, blank=True, null=True)
    documento_frontal = models.ImageField(upload_to='documentos/', blank=True, null=True)
    documento_posterior = models.ImageField(upload_to='documentos/', blank=True, null=True)
    selfie_verificacion = models.ImageField(upload_to='documentos/', blank=True, null=True)

    def puede_reservar_o_publicar(self):
        return self.email_verificado and self.telefono_verificado and self.identidad_verificada

    def __str__(self):
        return f"Perfil de {self.usuario.username} ({self.rol_activo})"


# ==============================================================================
# MÓDULO 2: ALOJAMIENTOS, MULTIMEDIA Y DISPONIBILIDAD (RF-05 a RF-09)
# ==============================================================================

class Servicio(models.Model):
    """Catálogo de servicios incluidos (WiFi, Piscina, Cocina, Parqueadero, etc.)"""
    nombre = models.CharField(max_length=50, unique=True)
    icono = models.CharField(max_length=50, blank=True, help_text="Clase de icono Bootstrap/FontAwesome")

    def __str__(self):
        return self.nombre


class Alojamiento(models.Model):
    TIPOS_ESPACIO = [
        ('CASA', 'Casa entera'),
        ('APTO', 'Apartamento'),
        ('HABITACION', 'Habitación privada'),
        ('CABANA', 'Cabaña / Finca'),
    ]
    ESTADOS = [
        ('BORRADOR', 'Borrador'),
        ('ACTIVO', 'Activo / Publicado'),
        ('PAUSADO', 'Pausado'),
        ('ARCHIVADO', 'Archivado'),
    ]
    POLITICAS_CANCELACION = [
        ('FLEXIBLE', 'Flexible (Reembolso 100% hasta 24h antes)'),
        ('MODERADA', 'Moderada (Reembolso 50% hasta 5 días antes)'),
        ('ESTRICTA', 'Estricta (Sin reembolso tras confirmar)'),
    ]

    anfitrion = models.ForeignKey(User, on_delete=models.CASCADE, related_name='alojamientos')
    
    # RF-05: Creación de alojamientos
    titulo = models.CharField(max_length=150)
    descripcion = models.TextField()
    tipo_espacio = models.CharField(max_length=20, choices=TIPOS_ESPACIO, default='APTO')
    ciudad = models.CharField(max_length=100)
    direccion = models.CharField(max_length=200)
    latitud = models.DecimalField(max_digits=9, decimal_places=6, blank=True, null=True)
    longitud = models.DecimalField(max_digits=9, decimal_places=6, blank=True, null=True)
    capacidad_maxima = models.PositiveIntegerField(default=1)
    huespedes_incluidos = models.PositiveIntegerField(default=1)
    reglas_casa = models.TextField(blank=True)
    servicios = models.ManyToManyField(Servicio, blank=True, related_name='alojamientos')

    # RF-07: Configuración de precios y tarifas
    precio_noche = models.DecimalField(max_digits=10, decimal_places=2)
    tarifa_limpieza = models.DecimalField(max_digits=10, decimal_places=2, default=0)
    cargo_huesped_extra = models.DecimalField(max_digits=10, decimal_places=2, default=0)
    descuento_semanal = models.PositiveIntegerField(default=0, validators=[MaxValueValidator(100)])
    descuento_mensual = models.PositiveIntegerField(default=0, validators=[MaxValueValidator(100)])

    # RF-08, RF-09, RF-11, RF-13: Estado, iCal, políticas y modalidad
    estado = models.CharField(max_length=15, choices=ESTADOS, default='BORRADOR')
    reserva_inmediata = models.BooleanField(default=True)
    politica_cancelacion = models.CharField(max_length=15, choices=POLITICAS_CANCELACION, default='FLEXIBLE')
    enlace_ical = models.URLField(blank=True, null=True)
    creado_en = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f"{self.titulo} - {self.ciudad}"


class MultimediaAlojamiento(models.Model):
    """RF-06: Fotos y videos con orden y descripción"""
    alojamiento = models.ForeignKey(Alojamiento, on_delete=models.CASCADE, related_name='multimedia')
    archivo = models.FileField(upload_to='alojamientos/')
    es_video = models.BooleanField(default=False)
    descripcion = models.CharField(max_length=200, blank=True)
    orden = models.PositiveIntegerField(default=0)

    class Meta:
        ordering = ['orden']

    def __str__(self):
        return f"Media #{self.orden} de {self.alojamiento.titulo}"


class BloqueoCalendario(models.Model):
    """RF-08: Fechas bloqueadas manualmente por el anfitrión o sincronizadas por iCal"""
    alojamiento = models.ForeignKey(Alojamiento, on_delete=models.CASCADE, related_name='bloqueos')
    fecha_inicio = models.DateField()
    fecha_fin = models.DateField()
    motivo = models.CharField(max_length=100, default='Bloqueado por anfitrión')

    def __str__(self):
        return f"Bloqueo {self.alojamiento.titulo}: {self.fecha_inicio} a {self.fecha_fin}"


# ==============================================================================
# MÓDULO 3: FAVORITOS Y RESERVAS (RF-12 a RF-15)
# ==============================================================================

class ListaFavoritos(models.Model):
    """RF-12: Listas personalizadas de deseos"""
    usuario = models.ForeignKey(User, on_delete=models.CASCADE, related_name='listas_favoritos')
    nombre = models.CharField(max_length=100)
    alojamientos = models.ManyToManyField(Alojamiento, blank=True, related_name='en_listas')
    creada_en = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f"{self.nombre} ({self.usuario.username})"


class Reserva(models.Model):
    ESTADOS_RESERVA = [
        ('PENDIENTE_APROBACION', 'Pendiente de aprobación del anfitrión'),
        ('PENDIENTE_PAGO', 'Pendiente de pago'),
        ('CONFIRMADA', 'Confirmada'),
        ('EN_CURSO', 'En curso (Check-in realizado)'),
        ('FINALIZADA', 'Finalizada'),
        ('RECHAZADA', 'Rechazada'),
        ('CANCELADA', 'Cancelada'),
        ('EXPIRADA', 'Expirada'),
    ]

    codigo_reserva = models.UUIDField(default=uuid.uuid4, editable=False, unique=True)
    alojamiento = models.ForeignKey(Alojamiento, on_delete=models.PROTECT, related_name='reservas')
    huesped = models.ForeignKey(User, on_delete=models.PROTECT, related_name='reservas_realizadas')
    
    fecha_checkin = models.DateField()
    fecha_checkout = models.DateField()
    numero_huespedes = models.PositiveIntegerField(default=1)
    
    # Desglose de precios congelado al momento de reservar
    subtotal_noches = models.DecimalField(max_digits=10, decimal_places=2)
    costo_limpieza = models.DecimalField(max_digits=10, decimal_places=2, default=0)
    costo_huespedes_extra = models.DecimalField(max_digits=10, decimal_places=2, default=0)
    descuento_aplicado = models.DecimalField(max_digits=10, decimal_places=2, default=0)
    total_pagar = models.DecimalField(max_digits=10, decimal_places=2)
    
    estado = models.CharField(max_length=25, choices=ESTADOS_RESERVA, default='PENDIENTE_PAGO')
    motivo_cancelacion = models.TextField(blank=True, null=True)
    creada_en = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f"Reserva {str(self.codigo_reserva)[:8]} - {self.alojamiento.titulo}"


# ==============================================================================
# MÓDULO 4: PAGOS, CHAT, RESEÑAS Y NOTIFICACIONES (RF-16 a RF-20 - TU PARTE)
# ==============================================================================

class TransaccionPago(models.Model):
    """RF-16 y RF-17: Pasarela de pagos, retención, liberación y comprobantes"""
    ESTADOS_PAGO = [
        ('RETENIDO', 'Fondos retenidos (Esperando Check-in)'),
        ('LIBERADO', 'Liberado al anfitrión'),
        ('REEMBOLSADO', 'Reembolsado al huésped'),
        ('FALLIDO', 'Pago rechazado / fallido'),
    ]

    reserva = models.ForeignKey(Reserva, on_delete=models.CASCADE, related_name='transacciones')
    numero_comprobante = models.CharField(max_length=30, unique=True)
    metodo_pago = models.CharField(max_length=50, default='Tarjeta Crédito/Débito')
    monto = models.DecimalField(max_digits=10, decimal_places=2)
    estado = models.CharField(max_length=15, choices=ESTADOS_PAGO, default='RETENIDO')
    fecha_transaccion = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f"Comprobante {self.numero_comprobante} - ${self.monto} ({self.estado})"


class Mensaje(models.Model):
    """RF-18: Mensajería interna vinculada a una reserva o consulta"""
    reserva = models.ForeignKey(Reserva, on_delete=models.CASCADE, related_name='mensajes', null=True, blank=True)
    alojamiento = models.ForeignKey(Alojamiento, on_delete=models.CASCADE, related_name='consultas')

class Resena(models.Model):
    reserva = models.ForeignKey(Reserva, on_delete=models.CASCADE, related_name='resenas')
    autor = models.ForeignKey(User, on_delete=models.CASCADE, related_name='resenas_escritas')
    destinatario = models.ForeignKey(User, on_delete=models.CASCADE, related_name='resenas_recibidas')
    
    calificacion_general = models.PositiveIntegerField(validators=[MinValueValidator(1), MaxValueValidator(5)])
    limpieza = models.PositiveIntegerField(validators=[MinValueValidator(1), MaxValueValidator(5)], default=5)
    comunicacion = models.PositiveIntegerField(validators=[MinValueValidator(1), MaxValueValidator(5)], default=5)
    ubicacion = models.PositiveIntegerField(validators=[MinValueValidator(1), MaxValueValidator(5)], default=5)
    
    comentario = models.TextField()
    publicada = models.BooleanField(default=False)
    creada_en = models.DateTimeField(auto_now_add=True)

    class Meta:
        unique_together = ('reserva', 'autor')

    def __str__(self):
        return f"Reseña de {self.autor.username} ({self.calificacion_general}★)"
    
class Notificacion(models.Model):
    usuario = models.ForeignKey(User, on_delete=models.CASCADE, related_name='notificaciones')
    titulo = models.CharField(max_length=120)
    mensaje = models.TextField()
    enlace = models.CharField(max_length=255, blank=True, null=True)
    leida = models.BooleanField(default=False)
    creada_en = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-creada_en']

    def __str__(self):
        return f"Notificación para {self.usuario.username}: {self.titulo}"
