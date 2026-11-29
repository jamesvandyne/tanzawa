# Themes

Each theme should put it's compiled assets in the `static` directory inside the theme's source directory.

To avoid conflicts, all assets inside static should be contained in a directory with the same name as the theme.

```
themes
├── README.md
└── platinum
    ├── static
    │   └── platinum
    │       └── style.css  # distribution
    └── style.css  # source (Tailwind v4: theme colors live in its @theme block)
```

The main stylesheet must be called `style.css`.

### Compiling Styles

Theme styles are built with the Tailwind CLI. The platinum theme is built as part of `npm run build` (see the `build:theme` script in `front/package.json`). To build a theme by hand, run from `front/`:

```
$ npx tailwindcss -i src/themes/platinum/style.css -o src/themes/platinum/static/platinum/style.css --minify
```
