import unittest

import torch

from train_impact_gnn import GraphConvolution


class GraphConvolutionTests(unittest.TestCase):
    def test_node_output_uses_neighbor_features(self):
        layer = GraphConvolution(1, 1)
        with torch.no_grad():
            layer.self_transform.weight.zero_()
            layer.self_transform.bias.zero_()
            layer.neighbor_transform.weight.fill_(1.0)

        features = torch.tensor([[0.0], [1.0]])
        adjacency = torch.tensor([[0.0, 1.0], [1.0, 0.0]])

        output = layer(features, adjacency)

        self.assertEqual(output.tolist(), [[1.0], [0.0]])


if __name__ == "__main__":
    unittest.main()
