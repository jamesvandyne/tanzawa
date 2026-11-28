const path = require('path');

// CSS is built by the Tailwind CLI (see the build:css / build:theme scripts).

const adminConfig = {
  entry: ['./src/application.js', 'form-request-submit-polyfill'],
  output: {
    filename: 'app.js',
    path: path.resolve(__dirname, '../static/js/'),
  },
  optimization: {
    minimize: true,
  }
};

const publicConfig = {
  entry: ['./src/public.js'],
  output: {
    filename: 'public.js',
    path: path.resolve(__dirname, '../static/js/'),
  },
  optimization: {
    minimize: true,
  }
};

module.exports = [adminConfig, publicConfig];
