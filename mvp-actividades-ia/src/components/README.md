# Catálogo central de componentes

Esta carpeta es la única fuente de verdad para la UI reutilizable del MVP.
Una remodelación visual debe poder cambiar estos componentes sin recorrer todas
las páginas y módulos.

## Componentes canónicos

| Tipo | Componente | Responsabilidad |
| --- | --- | --- |
| Acción | `Button` | Acciones primarias, secundarias, peligrosas y fantasma |
| Entrada | `Input` | Texto, número, fecha, contraseña y archivos |
| Selección | `Select` | Selecciones simples |
| Texto largo | `Textarea` | Descripciones y contenido editable |
| Contenedor | `Card` | Superficies y paneles consistentes |
| Datos | `Table` | Tablas con encabezado, filas y estados |
| Diálogo | `Modal` | Backdrop, encabezado, cierre y acciones |
| Búsqueda | `SearchInput` | Campo de búsqueda con icono y estado |
| Acciones | `ActionMenu` | Menú de acciones contextual |

## Reglas de uso

- Importar desde `src/components` o `src/components/index.ts`.
- No crear una variante local de estos componentes dentro de una feature.
- Las variantes se agregan como props y se documentan aquí.
- Los componentes reciben datos, `children` y callbacks; no conocen la API ni
  el dominio de cursos o actividades.
- Las clases visuales comunes pertenecen al componente o a sus estilos
  compartidos, no a cada página.

## Estado de migración

El MVP existente conserva componentes de feature y elementos nativos por
compatibilidad con la primera versión. No se deben crear nuevos elementos
duplicados. La migración se realiza por pantalla, empezando por las nuevas
features y dejando la zona protegida de ingesta para una autorización explícita.
