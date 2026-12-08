# Network Calculator — Cisco & Subnetting

Aplicación de escritorio en español para estudiar IPv4, diseñar VLAN y preparar configuraciones de Cisco Packet Tracer. La aplicación y los cálculos funcionan sin conexión.

## Instalación en Windows 11

El repositorio contiene el código fuente. Instala Python 3.13 x64 con Tcl/Tk y el lanzador `py`. Abre PowerShell en la carpeta del proyecto y ejecuta:

```powershell
py -3.13 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\iniciar.bat
```

La instalación de dependencias necesita acceso a PyPI o a un repositorio local de paquetes. Después de instalar, puedes abrir `iniciar.bat` con doble clic.

## Inicio y modo guiado

- **Crear nuevo proyecto** abre un asistente con ocho pasos. Elige el objetivo, agrega switches y departamentos, calcula las subredes, asigna puertos visualmente, define los troncales y genera los comandos. El paso final explica cómo verificar la red en Packet Tracer.
- **Continuar proyecto** vuelve al asistente. **Abrir proyecto** y **Proyectos recientes** recuperan archivos JSON. Los proyectos guardan el paso activo además de sus cálculos, equipos y enlaces. Ctrl+S abre Guardar y Ctrl+O abre un proyecto.
- **Prácticas 02 y 03** cargan datos editables en el asistente. En el paso de puertos puedes aplicar la plantilla del ejemplo o seleccionar los puertos a mano. La práctica 03 incluye tres pools DHCP, DNS configurable y pasos para preparar los servidores estáticos en Packet Tracer.
- En la barra lateral, **Herramientas avanzadas** da acceso directo a todas las calculadoras. Desde Máscaras puedes llevar la máscara a IPv4. En DHCP, el selector reutiliza subredes de IPv4, VLSM y el catálogo del proyecto.

## Uso avanzado

- **Calculadora IPv4.** Escribe una IP de host, la demanda de equipos y las reservas. El CIDR y la máscara decimal se sincronizan. Los resultados incluyen red, broadcast, wildcard, gateway, rangos de host y DHCP, y el saldo de IP.
- **Calculadora de máscaras.** Escribe equipos y reservas para obtener la máscara más específica que cumple la demanda. «Ver procedimiento» muestra cómo se elige la potencia de dos.
- **VLSM.** Escribe una red base alineada con su prefijo. Usa «Agregar departamento», «Editar» y «Quitar» para administrar las VLAN en la misma pantalla. Desplaza la tabla horizontalmente para ver todos los rangos. Selecciona cualquier VLAN para ver su barra y su máscara en binario. Si la red queda corta, se muestra un bloque alineado de mayor tamaño.
- **DHCP.** Introduce una dirección de red y la máscara decimal o el CIDR. Escribe exclusiones como `192.168.0.20, 192.168.0.40-192.168.0.45`. Las exclusiones contiguas o solapadas se consolidan y el resultado muestra todos los intervalos disponibles.
- **Generador Cisco.** Selecciona 2960 o 3560 y agrega VLAN y trunks. Escribe solo los números de puerto, como `1-4,7`, para FastEthernet 0/1 a 0/24 y GigabitEthernet 0/1 a 0/2 en los perfiles de Packet Tracer. Una SVI requiere IP y máscara. Para un pool en el 3560, proporciona su nombre y la SVI con la IP que actuará como gateway. Los nombres de VLAN y pools admiten letras ASCII, números, guiones y guiones bajos. Las opciones de transferencia reutilizan el catálogo compartido de VLAN entre dispositivos.
- **Tabla de máscaras y glosario.** Incluyen los prefijos /1 a /30 y los conceptos que se usan en las calculadoras.
- **Historial y configuración.** Usa «Guardar en historial» para conservar un resultado. Selecciónalo después para copiarlo, exportarlo o abrir su detalle. Guarda el tema y las reservas predeterminadas desde Configuración.

«Guardar proyecto» y «Cargar proyecto» usan archivos JSON locales con las entradas de las calculadoras y del generador. Las preferencias y el historial se guardan en `%LOCALAPPDATA%\NetworkCalculator`. «Copiar» utiliza el portapapeles de Windows. TXT usa texto tabulado o comandos IOS en texto plano. CSV incluye encabezados y usa UTF‑8 con BOM.

## Configurar varios dispositivos

1. Usa **Enviar al proyecto** desde IPv4, Máscaras, VLSM o DHCP para actualizar el catálogo compartido. **Continuar al generador Cisco** también abre el generador. El catálogo combina cálculos de la misma red y prefijo, mantiene los ID y nombres definidos en VLSM y traslada las exclusiones DHCP. Revisa los avisos cuando las redes se solapen o las exclusiones dejen capacidad insuficiente. Una máscara sin una subred asociada necesita una IPv4 una sola vez para entrar al catálogo.
2. En **Dispositivos del proyecto**, agrega o duplica los switches. Selecciona cada uno para editar su hostname, modelo, función, VLAN y puertos. Los 3560 configurados como Principal o Multicapa pueden usar las SVI del catálogo y tienen interruptores para DHCP y enrutamiento. El campo DNS del dispositivo configura la dirección que anuncian sus pools DHCP. Los switches de acceso pueden reutilizar las VLAN y aplicar PortFast a sus puertos.
3. En **Plantilla de puertos**, agrega pares de VLAN y puertos FastEthernet. Marca los dispositivos a los que quieras aplicar la plantilla. Los switches de acceso aparecen marcados inicialmente. Puedes editar sus asignaciones después en **VLAN y puertos de este dispositivo**. Para asociar un rango a una VLAN del catálogo basta con su ID y sus puertos.
4. Pulsa **Agregar troncal** para elegir ambos dispositivos, sus puertos GigabitEthernet y las VLAN permitidas. El comando se genera en los dos extremos según cada modelo. Con un solo switch puedes añadir un troncal local. Los trunks locales también sirven para enlaces a equipos ajenos al proyecto.
5. Pulsa **Generar configuración de todos los dispositivos** para abrir una pestaña por hostname. Puedes copiar o exportar el TXT de cada switch o descargar un ZIP con todos los TXT.

Usa **Cargar Práctica 02** para preparar `Switch-Host`, `Switch-01` y `Switch-02`. **Ver cableado** muestra qué puertos unen los switches y dónde conectar las PC en cada VLAN. El 3560 contiene las SVI, las exclusiones y los pools `DHCP-10`, `DHCP-20`, `DHCP-30` y `DHCP-40` con el enrutamiento deshabilitado. Los proyectos anteriores que contenían un solo switch se pueden abrir y guardar en el formato nuevo.

## Convenciones de cálculo

Se usan prefijos /1 a /30 y una capacidad utilizable de `2^(32 − prefijo) − 2`. Los equipos son los clientes que requieren IP además de las reservas. El gateway cuenta dentro de las reservas. Al introducir cero, se protege igualmente la IP del gateway. La IPv4 calculada usa como gateway la primera IP utilizable. En el generador Cisco, la IP de la SVI seleccionada actúa como gateway del pool.

La barra conserva un ancho mínimo para que direcciones individuales como red, gateway y broadcast sigan visibles en bloques grandes. El tamaño del bloque en la tabla es el salto en el octeto determinado por el prefijo. Por ejemplo, /23 salta de dos en dos en el tercer octeto.

El perfil 2960 de Packet Tracer permite una SVI de administración y genera trunks 802.1Q sin comando de encapsulación. El perfil multicapa 3560 incluye el control de enrutamiento, la encapsulación trunk y los pools DHCP. Los comandos se muestran para copiar al entorno de prácticas. La aplicación trabaja con IPv4.

## Práctica 02 · DHCP centralizado

Desde Inicio, abre **Práctica 02**. La red base es `192.168.0.0/23`. Cada VLAN reserva cinco IP, contando el gateway.

| VLAN | Red | Gateway | Reservadas | Rango DHCP | Capacidad |
|---|---|---|---|---|---:|
| 10 · Gerencia | 192.168.0.192/26 | 192.168.0.193 | 192.168.0.193–192.168.0.197 | 192.168.0.198–192.168.0.254 | 57 |
| 20 · Contabilidad | 192.168.0.128/26 | 192.168.0.129 | 192.168.0.129–192.168.0.133 | 192.168.0.134–192.168.0.190 | 57 |
| 30 · Ventas | 192.168.0.0/25 | 192.168.0.1 | 192.168.0.1–192.168.0.5 | 192.168.0.6–192.168.0.126 | 121 |
| 40 · Soporte | 192.168.1.0/27 | 192.168.1.1 | 192.168.1.1–192.168.1.5 | 192.168.1.6–192.168.1.30 | 25 |

## Práctica 03 · Enrutamiento entre VLAN

Desde Inicio, abre **Práctica 03**. El switch multicapa enruta entre las cuatro VLAN y entrega DHCP a Administración, Ventas y Soporte. La VLAN de Servidores utiliza direcciones estáticas. El asistente indica cómo configurar y comprobar DNS y HTTP en Packet Tracer.

## Pruebas y compilación

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
.\.venv\Scripts\python.exe -m pip install -r requirements-build.txt
.\build.bat
```

La prueba gráfica usa una sesión de escritorio y almacena sus archivos en una carpeta temporal. PyInstaller genera `dist\NetworkCalculator.exe`, que se puede abrir con doble clic. El ejecutable y los archivos intermedios se excluyen de Git. `main.py` inicia la interfaz, `core/` contiene la lógica, `ui/` contiene las vistas, `utils/` implementa persistencia y exportación y `tests/` contiene las pruebas.
